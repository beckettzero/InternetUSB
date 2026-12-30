#!/bin/sh
# Ubuntu: apt install openjdk-17-jdk-headless aapt apksigner zipalign dalvik-exchange android-sdk-platform-23
set -e
cd "$(dirname "$0")/android"
JAR=/usr/lib/android-sdk/platforms/android-23/android.jar
rm -rf build && mkdir -p build/classes build/gen
aapt package -f -m -J build/gen -M AndroidManifest.xml -S res -I $JAR
javac -encoding utf-8 -nowarn -source 8 -target 8 -bootclasspath $JAR -d build/classes src/com/usbnet/*.java build/gen/com/usbnet/R.java
dalvik-exchange --dex --output=build/classes.dex build/classes
aapt package -f -M AndroidManifest.xml -S res -I $JAR -F build/sin_firmar.apk
(cd build && aapt add sin_firmar.apk classes.dex >/dev/null)
zipalign -f 4 build/sin_firmar.apk build/alineado.apk
[ -f ../clave.jks ] || keytool -genkeypair -keystore ../clave.jks -storepass android -keypass android -alias k -keyalg RSA -validity 10000 -dname CN=usbnet
apksigner sign --ks ../clave.jks --ks-pass pass:android --out ../InternetUSB.apk build/alineado.apk
