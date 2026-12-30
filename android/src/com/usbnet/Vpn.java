package com.usbnet;
import android.app.*;
import android.content.Intent;
import android.net.VpnService;
import android.os.*;
import android.widget.Toast;
import java.io.*;
import java.net.*;

public class Vpn extends VpnService {
    static volatile int estado;              // 0 apagado, 1 esperando la PC, 2 conectado
    private volatile boolean quiere;
    private volatile Socket sock;
    private volatile DataOutputStream out;
    private ParcelFileDescriptor tun;

    public int onStartCommand(Intent i, int flags, int id) {
        if (i != null && "stop".equals(i.getAction())) {
            apagar();
            stopSelf();
            return START_NOT_STICKY;
        }
        arrancar();
        return START_STICKY;                 // si el sistema lo cierra, vuelve a levantarlo
    }

    private synchronized void arrancar() {
        if (quiere) return;
        quiere = true;
        estado = 1;
        avisar("Buscando la PC...");
        new Thread() { public void run() { bucle(); } }.start();
    }

    /** Segundo plano: si se corta el cable o la PC, reintenta solo hasta que pulses Desconectar. */
    private void bucle() {
        boolean primera = true;
        while (quiere) {
            try {
                conectar(primera);
                primera = false;
            } catch (Exception e) { }
            cerrarSocket();
            if (!quiere) break;
            if (estado == 2) toast("Conexion perdida, reconectando...");
            estado = 1;
            avisar("Esperando la PC... revisa el cable y el programa");
            try { Thread.sleep(2000); } catch (InterruptedException e) { }
        }
    }

    private void conectar(boolean primera) throws Exception {
        Socket s = new Socket();
        s.connect(new InetSocketAddress("127.0.0.1", 31416), 3000);
        s.setSoTimeout(500);                 // sin programa en la PC, adb cierra enseguida
        try {
            if (s.getInputStream().read() < 0) throw new IOException();
        } catch (SocketTimeoutException ok) { }
        s.setSoTimeout(0);
        s.setTcpNoDelay(true);
        crearTun();
        out = new DataOutputStream(new BufferedOutputStream(s.getOutputStream(), 4096));
        sock = s;
        estado = 2;
        avisar("Usando el internet de la PC");
        toast(primera ? "Conectado" : "Reconectado");
        DataInputStream in = new DataInputStream(s.getInputStream());
        FileOutputStream salida = new FileOutputStream(tun.getFileDescriptor());
        byte[] p = new byte[65535];
        while (quiere) {
            int n = in.readUnsignedShort();
            in.readFully(p, 0, n);
            salida.write(p, 0, n);
        }
    }

    /** El tunel se crea una vez y se conserva entre reconexiones: asi nada se escapa por los datos. */
    private synchronized void crearTun() throws IOException {
        if (tun != null) return;
        Builder b = new Builder().setSession("Internet USB").setMtu(1500)
            .addAddress("10.0.0.2", 32).addRoute("0.0.0.0", 0).addDnsServer("8.8.8.8");
        try { b.addDisallowedApplication(getPackageName()); } catch (Exception e) { }
        b.setBlocking(true);
        tun = b.establish();
        if (tun == null) throw new IOException("sin permiso de VPN");
        final ParcelFileDescriptor fd = tun;
        new Thread() { public void run() { subir(fd); } }.start();
    }

    private void subir(ParcelFileDescriptor fd) {
        try {
            FileInputStream in = new FileInputStream(fd.getFileDescriptor());
            byte[] p = new byte[32767];
            int n;
            while (quiere && (n = in.read(p)) >= 0) {
                DataOutputStream o = out;
                if (n == 0 || o == null) continue;        // sin PC: se descarta
                try {
                    o.writeShort(n);
                    o.write(p, 0, n);
                    o.flush();
                } catch (IOException e) { cerrarSocket(); }
            }
        } catch (IOException e) { }
    }

    private void avisar(String texto) {
        if (!quiere) return;
        PendingIntent abrir = PendingIntent.getActivity(this, 0, new Intent(this, Main.class), 0);
        PendingIntent cortar = PendingIntent.getService(this, 1,
            new Intent(this, Vpn.class).setAction("stop"), 0);
        startForeground(1, new Notification.Builder(this)
            .setSmallIcon(R.drawable.aviso)
            .setContentTitle(estado == 2 ? "Internet USB conectado" : "Internet USB esperando")
            .setContentText(texto)
            .setColor(Main.CIAN)
            .setOngoing(true)
            .setContentIntent(abrir)
            .addAction(R.drawable.aviso, "Desconectar", cortar)
            .build());
    }

    private void toast(final String m) {
        new Handler(Looper.getMainLooper()).post(new Runnable() {
            public void run() { Toast.makeText(Vpn.this, m, Toast.LENGTH_SHORT).show(); }
        });
    }

    private void cerrarSocket() {
        out = null;
        Socket s = sock;
        sock = null;
        try { if (s != null) s.close(); } catch (IOException e) { }
    }

    private synchronized void apagar() {
        quiere = false;
        estado = 0;
        cerrarSocket();
        try { if (tun != null) tun.close(); } catch (IOException e) { }
        tun = null;
        stopForeground(true);
    }

    public void onDestroy() { apagar(); }
    public void onRevoke() { apagar(); stopSelf(); }
}
