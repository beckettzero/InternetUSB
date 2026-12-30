#!/usr/bin/env python3
"""Internet de la PC al celular por USB. Requiere Python 3.8+ y adb."""
import asyncio, os, queue, shutil, socket, struct, subprocess, sys, threading, time, traceback
import tkinter as tk
from tkinter import ttk

PORT, MSS = 31416, 1400
FIN, SYN, RST, PSH, ACK = 1, 2, 4, 8, 16

def csum(d):
    if len(d) % 2: d += b'\0'
    s = sum(struct.unpack('!%dH' % (len(d) // 2), d))
    while s >> 16: s = (s & 0xffff) + (s >> 16)
    return ~s & 0xffff

def ip_packet(src, dst, proto, seg):
    pos = 16 if proto == 6 else 6
    c = csum(src + dst + struct.pack('!BBH', 0, proto, len(seg)) + seg)
    if proto == 17 and c == 0: c = 0xffff
    seg = seg[:pos] + struct.pack('!H', c) + seg[pos + 2:]
    h = struct.pack('!BBHHHBBH4s4s', 0x45, 0, 20 + len(seg), 0, 0x4000, 64, proto, 0, src, dst)
    return h[:10] + struct.pack('!H', csum(h)) + h[12:] + seg

def dns_pc():
    try:
        if os.name == 'nt':
            t = subprocess.run(['powershell', '-NoProfile', '-Command',
                '(Get-DnsClientServerAddress -AddressFamily IPv4).ServerAddresses'],
                capture_output=True, text=True, timeout=15, creationflags=0x08000000).stdout
        else:
            t = ' '.join(l.split()[1] for l in open('/etc/resolv.conf') if l.startswith('nameserver'))
        return next((ip for ip in t.split() if not ip.startswith('169.254')), None)
    except Exception:
        return None

DNS = None

class Tcp:
    def __init__(self, hub, key, seq, win):
        self.hub, self.key, self.win = hub, key, win
        self.rcv = (seq + 1) & 0xffffffff      # siguiente byte esperado del celular
        self.una = self.nxt = 1000             # sin confirmar / siguiente a enviar
        self.q, self.room = asyncio.Queue(), asyncio.Event()
        self.writer, self.tasks = None, []
        self.fin_in = self.fin_out = False

    def send(self, flags, data=b'', opts=b''):
        src, sport, dst, dport = self.key
        off = (20 + len(opts)) // 4 << 4
        seg = struct.pack('!HHIIBBHHH', dport, sport, self.nxt, self.rcv, off, flags, 65535, 0, 0) + opts + data
        self.hub.out(ip_packet(dst, src, 6, seg))
        self.nxt = (self.nxt + len(data) + bool(flags & (SYN | FIN))) & 0xffffffff

    async def run(self):
        _, _, dst, dport = self.key
        if dport == 853:                      # DNS privado: que use el normal
            self.send(RST | ACK); self.close(); return
        try:
            reader, self.writer = await asyncio.wait_for(
                asyncio.open_connection(socket.inet_ntoa(dst), dport), 10)
        except (OSError, asyncio.TimeoutError):
            self.send(RST | ACK); self.close(); return
        self.send(SYN | ACK, opts=struct.pack('!BBH', 2, 4, MSS))
        self.tasks.append(asyncio.ensure_future(self.upload()))
        try:
            while True:
                data = await reader.read(MSS)
                if not data: break
                while ((self.nxt - self.una) & 0xffffffff) + len(data) > max(self.win, MSS):
                    self.room.clear(); await self.room.wait()
                self.send(PSH | ACK, data)
                await self.hub.drain()
            self.send(FIN | ACK); self.fin_out = True
        except OSError:
            self.send(RST | ACK); self.close()

    async def upload(self):
        try:
            while True:
                data = await self.q.get()
                if data is None:
                    self.writer.write_eof()
                else:
                    self.writer.write(data); await self.writer.drain()
                self.send(ACK)
        except OSError:
            self.send(RST | ACK); self.close()

    def packet(self, seq, ack, flags, win, data):
        if flags & RST: return self.close()
        if flags & ACK and self.writer:
            if (ack - self.una) & 0xffffffff <= (self.nxt - self.una) & 0xffffffff:
                self.una, self.win = ack, win
                self.room.set()
        if (data or flags & FIN) and self.writer:
            if seq != self.rcv: return self.send(ACK)   # repetido o fuera de orden
            if data:
                self.rcv = (self.rcv + len(data)) & 0xffffffff
                self.q.put_nowait(data)
            if flags & FIN:
                self.rcv = (self.rcv + 1) & 0xffffffff
                self.fin_in = True
                self.q.put_nowait(None)
        if self.fin_in and self.fin_out and self.una == self.nxt:
            asyncio.get_running_loop().call_later(2, self.close)

    def close(self):
        if self.hub.tcp.get(self.key) is self: del self.hub.tcp[self.key]
        if self.writer: self.writer.close()
        for t in self.tasks:
            if t is not asyncio.current_task(): t.cancel()

class Udp(asyncio.DatagramProtocol):
    def __init__(self, hub, key):
        self.hub, self.key, self.t, self.pending, self.timer = hub, key, None, [], None
        self.touch()
    def touch(self):
        if self.timer: self.timer.cancel()
        self.timer = asyncio.get_running_loop().call_later(60, self.close)
    def connection_made(self, t):
        self.t = t
        for d in self.pending: t.sendto(d)
        self.pending = []
    def send(self, d):
        self.touch()
        if self.t: self.t.sendto(d)
        else: self.pending.append(d)
    def datagram_received(self, d, addr):
        self.touch()
        if len(d) > 65000: return
        src, sport, dst, dport = self.key
        self.hub.out(ip_packet(dst, src, 17, struct.pack('!HHHH', dport, sport, 8 + len(d), 0) + d))
    def error_received(self, e): pass
    def close(self):
        self.timer.cancel()
        self.hub.udp.pop(self.key, None)
        if self.t: self.t.close()

class Hub:
    def __init__(self, writer):
        self.w, self.tcp, self.udp = writer, {}, {}
    def out(self, p):
        if not self.w.is_closing(): self.w.write(struct.pack('!H', len(p)) + p)
    async def drain(self):
        await self.w.drain()

    def handle(self, p):
        if len(p) < 28 or p[0] >> 4 != 4 or struct.unpack('!H', p[6:8])[0] & 0x3fff:
            return                                      # solo IPv4 sin fragmentar
        ihl, proto = (p[0] & 15) * 4, p[9]
        src, dst, s = p[12:16], p[16:20], p[ihl:struct.unpack('!H', p[2:4])[0]]
        if proto not in (6, 17): return
        sport, dport = struct.unpack('!HH', s[:4])
        key = (src, sport, dst, dport)
        if proto == 17 and dport == 443:
            return self.rechazar(p[:ihl + 8], src, dst)
        if proto == 17:
            u = self.udp.get(key)
            if not u:
                u = self.udp[key] = Udp(self, key)
                asyncio.ensure_future(self.open_udp(u))
            return u.send(s[8:])
        seq, ack, off, flags, win = struct.unpack('!IIBBH', s[4:16])
        c = self.tcp.get(key)
        if flags & SYN and not flags & ACK:
            if not c:
                c = self.tcp[key] = Tcp(self, key, seq, win)
                c.tasks.append(asyncio.ensure_future(c.run()))
        elif c:
            c.packet(seq, ack, flags, win, s[(off >> 4) * 4:])
        elif not flags & RST:                           # conexión desconocida: reiniciar
            r = struct.pack('!HHIIBBHHH', dport, sport, ack, 0, 0x50, RST, 0, 0, 0)
            self.out(ip_packet(dst, src, 6, r))

    def rechazar(self, original, src, dst):
        icmp = struct.pack('!BBHI', 3, 3, 0, 0) + original
        icmp = icmp[:2] + struct.pack('!H', csum(icmp)) + icmp[4:]
        h = struct.pack('!BBHHHBBH4s4s', 0x45, 0, 20 + len(icmp), 0, 0, 64, 1, 0, dst, src)
        self.out(h[:10] + struct.pack('!H', csum(h)) + h[12:] + icmp)

    async def open_udp(self, u):
        _, _, dst, dport = u.key
        try:
            await asyncio.get_running_loop().create_datagram_endpoint(
                lambda: u, remote_addr=(DNS if dport == 53 and DNS else socket.inet_ntoa(dst), dport))
        except OSError:
            u.close()

async def client(reader, writer):
    print('Celular conectado')
    hub = Hub(writer)
    try:
        while True:
            n = struct.unpack('!H', await reader.readexactly(2))[0]
            hub.handle(await reader.readexactly(n))
    except (OSError, asyncio.IncompleteReadError):
        pass
    finally:
        for c in list(hub.tcp.values()) + list(hub.udp.values()): c.close()
        writer.close()
        print('Celular desconectado')


# ---------------- Ventana ----------------
AQUI = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__))
RECURSOS = getattr(sys, '_MEIPASS', AQUI)     # el APK va dentro del exe
SIN_CONSOLA = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
eventos = queue.Queue()
bytes_ = {'sub': 0, 'baj': 0}

def print(msg):                      # los mensajes van a la ventana
    eventos.put(('log', msg))

_out, _handle = Hub.out, Hub.handle
def _contar_bajada(self, p):
    bytes_['baj'] += len(p); _out(self, p)
def _contar_subida(self, p):
    bytes_['sub'] += len(p); _handle(self, p)
Hub.out, Hub.handle = _contar_bajada, _contar_subida

def buscar_adb():
    local = os.path.join(AQUI, 'adb.exe' if os.name == 'nt' else 'adb')
    return local if os.path.exists(local) else shutil.which('adb')

def adb(*args):
    r = subprocess.run([buscar_adb(), *args], capture_output=True, text=True,
                       timeout=120, creationflags=SIN_CONSOLA)
    return r.returncode == 0, (r.stdout + r.stderr).strip()

async def servir(parar):
    global DNS
    DNS = await asyncio.get_running_loop().run_in_executor(None, dns_pc)
    print('DNS de la PC: ' + (DNS or 'no detectado, se usa 8.8.8.8'))
    server = await asyncio.start_server(client, '127.0.0.1', PORT)
    loop, antes, ultimo_anclaje = asyncio.get_running_loop(), None, 0
    try:
        while not parar.is_set():
            ok, texto = await loop.run_in_executor(None, adb, 'reverse', f'tcp:{PORT}', f'tcp:{PORT}')
            if ok != antes:
                antes = ok
                eventos.put(('usb', ok))
                print('USB listo: pulsa CONECTAR en el celular' if ok else 'Esperando celular: ' + texto)
            if ok:   # ¿el celular comparte SU internet a la PC (anclaje USB)? Es al revés: se corta
                ok2, modo = await loop.run_in_executor(None, adb, 'shell', 'getprop', 'sys.usb.state')
                if ok2 and any(x in modo for x in ('rndis', 'ncm')) and time.time() - ultimo_anclaje > 10:
                    ultimo_anclaje = time.time()
                    print('Anclaje USB detectado (internet del celular hacia la PC): lo desactivo')
                    ok3, t = await loop.run_in_executor(None, adb, 'shell', 'svc', 'usb', 'setFunctions', 'mtp')
                    if not ok3:
                        print('No pude desactivarlo solo. Apaga "Compartir internet por USB" en el celular. ' + t)
            for _ in range(15):
                if parar.is_set(): break
                await asyncio.sleep(0.2)
    finally:
        server.close()
        await loop.run_in_executor(None, adb, 'reverse', '--remove', f'tcp:{PORT}')

FONDO, PANEL, CIAN, AMARILLO, GRIS, VERDE = '#07131b', '#14303a', '#00d9ee', '#fced0a', '#a9c3cc', '#3ddc97'
LETRA = 'Segoe UI'

def marca(padre, palabras, tam):
    """[][PALABRA][][PALABRA][] con corchetes en cian."""
    m = tk.Frame(padre, bg=FONDO)
    partes = ['[][', palabras[0], '][][', palabras[1], '][]']
    for i, t in enumerate(partes):
        tk.Label(m, text=t, bg=FONDO, fg='white' if i % 2 else CIAN, bd=0, padx=0,
                 font=(LETRA, tam, 'bold')).pack(side='left')
    return m

class App:
    def __init__(self, root):
        self.root, self.parar, self.hilo = root, threading.Event(), None
        self.ultimo = (0, 0)
        root.title('[][INTERNET][][USB][] · BY [][BECKETT][][ELL][]')
        root.geometry('560x500'); root.minsize(500, 420); root.configure(bg=FONDO)
        f = tk.Frame(root, bg=FONDO, padx=18, pady=14); f.pack(fill='both', expand=True)
        marca(f, ('INTERNET', 'USB'), 20).pack()
        by = tk.Frame(f, bg=FONDO); by.pack(pady=(0, 10))
        tk.Label(by, text='BY', bg=FONDO, fg=GRIS, font=(LETRA, 11, 'bold')).pack(side='left', padx=(0, 6))
        marca(by, ('BECKETT', 'ELL'), 11).pack(side='left')
        panel = tk.Frame(f, bg=PANEL, padx=12, pady=10); panel.pack(fill='x')
        self.estado = tk.Label(panel, text='● Detenido', fg=GRIS, bg=PANEL, font=(LETRA, 15, 'bold'))
        self.estado.pack()
        self.trafico = tk.Label(panel, text='', bg=PANEL, fg=CIAN, font=(LETRA, 10))
        self.trafico.pack()
        def boton(texto, cmd):
            x = tk.Button(f, text=texto, command=cmd, bg=AMARILLO, fg=FONDO, activebackground=CIAN,
                          relief='flat', bd=0, cursor='hand2', font=(LETRA, 11, 'bold'), pady=6)
            x.pack(fill='x', pady=(8, 0)); return x
        self.boton = boton('INICIAR  →', self.alternar)
        boton('INSTALAR APK EN EL CELULAR', self.instalar)
        self.caja = tk.Text(f, height=8, state='disabled', wrap='word', bg=PANEL, fg='white',
                            relief='flat', padx=8, pady=6, font=(LETRA, 9))
        self.caja.pack(fill='both', expand=True, pady=(10, 0))
        root.protocol('WM_DELETE_WINDOW', self.cerrar)
        self.revisar()
        self.contar()
        root.after(600, self.alternar)       # arranca solo al abrir

    def poner(self, texto, color):
        self.estado.config(text='● ' + texto, fg=color)

    def activo(self):
        return self.hilo is not None and self.hilo.is_alive()

    def alternar(self):
        if self.activo():
            self.parar.set()
            return
        if not buscar_adb():
            print('No se encontró adb. Copia Platform-Tools junto a este programa o agrégalo al PATH.')
            return
        self.parar.clear()
        self.hilo = threading.Thread(target=self.trabajar, daemon=True)
        self.hilo.start()
        self.boton.config(text='DETENER')
        self.poner('Esperando celular', AMARILLO)

    def trabajar(self):
        while not self.parar.is_set():       # si algo falla, se reinicia solo
            try:
                asyncio.run(servir(self.parar))
            except Exception as e:
                print(f'Error: {e}. Reintentando...')
                time.sleep(2)
        eventos.put(('fin', None))

    def instalar(self):
        apk = os.path.join(RECURSOS, 'InternetUSB.apk')
        if not buscar_adb() or not os.path.exists(apk):
            print('Necesito adb y el archivo InternetUSB.apk junto a este programa.')
            return
        print('Instalando APK...')
        def tarea():
            try:
                ok, texto = adb('install', '-r', apk)
                print('APK instalado' if ok else 'No se pudo instalar: ' + texto)
            except Exception as e:
                print(f'No se pudo instalar: {e}')
        threading.Thread(target=tarea, daemon=True).start()

    def revisar(self):
        while not eventos.empty():
            tipo, v = eventos.get()
            if tipo == 'log':
                self.caja.config(state='normal')
                self.caja.insert('end', time.strftime('%H:%M:%S  ') + v + '\n')
                self.caja.see('end')
                self.caja.config(state='disabled')
                if v == 'Celular conectado': self.poner('Conectado', VERDE)
                if v == 'Celular desconectado' and self.activo(): self.poner('Esperando celular', AMARILLO)
            elif tipo == 'usb' and not v:
                self.poner('Esperando celular', AMARILLO)
            elif tipo == 'fin':
                self.boton.config(text='INICIAR  →')
                self.poner('Detenido', GRIS)
        self.root.after(200, self.revisar)

    def contar(self):
        s, b = bytes_['sub'], bytes_['baj']
        self.trafico.config(text=f'Bajada {(b - self.ultimo[1]) / 1024:.0f} KB/s   '
            f'Subida {(s - self.ultimo[0]) / 1024:.0f} KB/s   Total {(s + b) / 1048576:.1f} MB')
        self.ultimo = (s, b)
        self.root.after(1000, self.contar)

    def cerrar(self):
        self.parar.set()
        if self.hilo: self.hilo.join(5)
        self.root.destroy()

if __name__ == '__main__':
    try:
        root = tk.Tk()
        App(root)
        root.mainloop()
    except Exception:
        from tkinter import messagebox
        messagebox.showerror('Internet USB - error', traceback.format_exc())
