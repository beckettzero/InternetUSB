<p align="center">
  <img src="docs/banner.svg" alt="[][INTERNET][][USB][] — BY [][BECKETT][][ELL][]" width="100%">
</p>

<p align="center">
  <img alt="Windows" src="https://img.shields.io/badge/PC-Windows%2010%2F11-00d9ee?style=flat-square&labelColor=07131b">
  <img alt="Android" src="https://img.shields.io/badge/Android-5.0%2B-fced0a?style=flat-square&labelColor=07131b">
  <img alt="Sin root" src="https://img.shields.io/badge/root-no%20necesario-3ddc97?style=flat-square&labelColor=07131b">
  <img alt="Versión" src="https://img.shields.io/badge/versi%C3%B3n-6.0-00d9ee?style=flat-square&labelColor=07131b">
</p>

**Internet USB** le da al celular el internet de tu PC usando solo el cable USB. Está pensado para teléfonos con el **módulo wifi dañado**, pero sirve para cualquier Android que no pueda conectarse a una red.

No usa el wifi del celular, no necesita root y no pasa por el "anclaje a red" del teléfono: la PC hace de puerta de enlace y el celular ve una conexión VPN local.

<p align="center">
  <img src="docs/ventana-pc.png" alt="Ventana del programa de la PC" width="420">
</p>

---

## Contenido

- [Descarga](#descarga)
- [Inicio rápido](#inicio-rápido)
- [Qué hace](#qué-hace)
- [Que los datos móviles no se gasten](#que-los-datos-móviles-no-se-gasten)
- [Solución de problemas](#solución-de-problemas)
- [Cómo funciona](#cómo-funciona)
- [Compilar desde el código](#compilar-desde-el-código)
- [Limitaciones](#limitaciones)

---

## Descarga

| Archivo | Para qué sirve |
|---|---|
| [`InternetUSB.zip`](InternetUSB.zip) | **Versión portable para Windows 64 bits.** Trae el programa de la PC, el APK, su propio Python y `adb`. No hay que instalar nada. |
| [`InternetUSB.apk`](InternetUSB.apk) | Solo la app del celular, por si ya tienes el programa de la PC. |

---

## Inicio rápido

### 1. En el celular (una sola vez)

1. Ve a **Ajustes → Acerca del teléfono** y toca 7 veces **Número de compilación**.
2. En **Opciones de desarrollador**, activa **Depuración USB**.
3. Conecta el cable a la PC y acepta el aviso de autorización.

### 2. En la PC

1. Extrae **todo** el `InternetUSB.zip` en una carpeta (no lo abras desde dentro del ZIP).
2. Abre **`InternetUSB.exe`**. Se inicia solo y queda esperando al celular.
3. Pulsa **INSTALAR APK EN EL CELULAR**.

### 3. De nuevo en el celular

1. Abre **Internet USB**.
2. Pulsa **CONECTAR** y acepta el permiso de VPN.

Cuando la ventana de la PC diga **Conectado** y aparezca la notificación en el celular, ya estás navegando por el cable.

> Si Windows muestra un aviso de SmartScreen o el antivirus se queja, es porque el `.exe` no está firmado. El código completo está en este repositorio.

---

## Qué hace

**En la PC**

- Arranca solo al abrirlo y se reinicia si algo falla.
- Muestra el estado, la velocidad de bajada y subida y el total transferido.
- Instala el APK en el celular con un botón.
- Usa el **DNS de tu PC**, no uno fijo, para que funcione en redes institucionales que bloquean DNS públicos.
- Si el celular activa "Compartir internet por USB" hacia la PC (el sentido contrario), lo detecta y lo desactiva para que el internet siga yendo de la PC al celular.

**En el celular**

- Servicio en **segundo plano** con notificación y botón **Desconectar**.
- **Reconexión automática**: si se suelta el cable o cierras el programa de la PC, reintenta cada 2 segundos hasta que lo detengas tú.
- Estados claros: `CONECTADO`, `ESPERANDO LA PC...` y `DESCONECTADO`.
- Icono adaptable y diseño oscuro con la paleta del proyecto.

---

## Que los datos móviles no se gasten

Algunas apps (YouTube, por ejemplo) dicen "sin conexión" si el teléfono no tiene ninguna red real debajo de la VPN. Por eso conviene dejar los **datos móviles encendidos** y usar el bloqueo de Android para que nada salga por ahí:

1. En la app, toca **BLOQUEAR DATOS (AJUSTES VPN)**.
2. Entra al engrane junto a **Internet USB**.
3. Activa **VPN siempre activa** y **Bloquear conexiones sin VPN**.

Con eso, todo el tráfico va por el cable. Si lo sueltas, las apps se quedan sin internet en vez de usar tu plan, y la app se reconecta sola cuando vuelves a enchufar.

Para volver a usar tus datos con normalidad, apaga **Bloquear conexiones sin VPN** y **VPN siempre activa** en esa misma pantalla.

> La app **no puede crear ni cambiar un APN**: Android reserva eso al sistema y a la operadora.

---

## Solución de problemas

| Síntoma | Qué probar |
|---|---|
| La PC dice "Esperando celular" | Revisa el cable (que sea de datos), la **Depuración USB** y que hayas aceptado el aviso de autorización en el teléfono. |
| El celular se queda en "ESPERANDO LA PC..." | La ventana de la PC debe estar abierta y en estado de espera. Prueba desconectar y volver a conectar el cable. |
| Chrome y WhatsApp van, pero YouTube dice "sin conexión" | Enciende los **datos móviles**, activa el bloqueo de la sección anterior, fuerza el cierre de YouTube y ábrelo otra vez. |
| La app del celular no se actualiza | Desinstala la versión anterior primero (Android rechaza actualizar un APK firmado con otra clave). |
| El programa no encuentra `adb` | Usa la versión portable completa, o copia `adb.exe`, `AdbWinApi.dll` y `AdbWinUsbApi.dll` junto al `.exe`. |
| Windows no detecta el teléfono | Instala el driver USB del fabricante del celular. |

---

## Cómo funciona

```
 ┌─────────────┐   cable USB (adb reverse)   ┌──────────────────┐        ┌──────────┐
 │  Celular    │ ◄────────────────────────► │  PC (Python)     │ ◄────► │ Internet │
 │  VpnService │   paquetes IP envueltos     │  servidor_gui    │        └──────────┘
 └─────────────┘   en un socket TCP local    └──────────────────┘
```

1. El celular crea una **VPN local** (`VpnService`) que captura todos los paquetes IP de las apps.
2. Esos paquetes viajan por un socket TCP hacia la PC a través de `adb reverse`, sobre el cable USB.
3. El programa de la PC **reconstruye las conexiones** TCP y UDP de cada paquete y las abre hacia internet con sockets normales, sin drivers ni permisos de administrador.
4. Las respuestas regresan por el mismo túnel y se escriben en la interfaz VPN del teléfono.

Detalles que importan:

- **QUIC** (UDP 443) se rechaza a propósito con un ICMP "puerto inalcanzable", para que YouTube y Chrome cambien a TCP de inmediato, que sí atraviesa el túnel bien.
- **DNS privado** (puerto 853) también se rechaza para que el sistema use el DNS normal.
- El túnel VPN se mantiene abierto entre reconexiones, así el bloqueo de datos nunca deja una "ventana" por donde se escape tráfico.

---

## Compilar desde el código

```
.
├── pc/servidor_gui.pyw        Programa de la PC (Python 3.8+, solo biblioteca estándar)
├── android/                   App del celular (Java, sin Gradle)
│   ├── AndroidManifest.xml
│   ├── res/
│   └── src/com/usbnet/        Main.java (interfaz) y Vpn.java (servicio)
├── compilar.sh                Compila, alinea y firma el APK
├── InternetUSB.apk            APK ya compilado
└── InternetUSB.zip            Versión portable para Windows
```

**Programa de la PC.** Necesita Python 3.8 o más nuevo con Tk y `adb` en el PATH o junto al archivo:

```
python pc/servidor_gui.pyw
```

**APK.** En Ubuntu/Debian:

```
sudo apt install openjdk-17-jdk-headless aapt apksigner zipalign dalvik-exchange android-sdk-platform-23
sh compilar.sh
```

El APK queda en `InternetUSB.apk`. La primera vez el script crea su propia clave de firma (`clave.jks`, que **no** se sube al repositorio). Como será distinta a la del APK que ya está publicado, desinstala la versión anterior antes de instalar la tuya.

---

## Limitaciones

- Solo **IPv4**; el tráfico IPv6 no pasa por el túnel.
- `ping` (ICMP) no responde, aunque haya internet.
- Algunas apps pueden mostrar "sin conexión" si no detectan una red real; ver [que los datos móviles no se gasten](#que-los-datos-móviles-no-se-gasten).
- Si tu PC sale a internet por un **proxy**, aún no está contemplado.
- La versión 6.0 (reconexión automática y corte del anclaje inverso) se probó en simulación; el corte del anclaje depende del modelo del celular y puede pedirte apagarlo a mano.

---

<p align="center">
  <sub>BY <b>[][BECKETT][][ELL][]</b></sub>
</p>
