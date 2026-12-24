#!/usr/bin/env bash
# Linux, JDK 17 or 21, Android SDK platform and build tools 35.
set -euo pipefail
cd "$(dirname "$0")"
src="$PWD"
sdk="${ANDROID_HOME:?Set ANDROID_HOME}"
b="${BUILD_TOOLS:-$sdk/build-tools/35.0.0}"
a="${ANDROID_JAR:-$sdk/platforms/android-35/android.jar}"
mkdir -p build
cd build
mkdir -p deps
fetch(){
    if ! echo "$2  deps/$1" | sha256sum -c - >/dev/null 2>&1; then
        curl --fail --retry 3 -LsS "https://repo.maven.apache.org/maven2/$3" -o "deps/$1"
    fi
    echo "$2  deps/$1" | sha256sum -c -
}
fetch box.aar 30277f879cfd571db2a137582c95516a0d4ea6778e945519bc58ca93d57d88c7 com/tom-roush/pdfbox-android/2.0.27.0/pdfbox-android-2.0.27.0.aar
fetch qr.jar 8d8064c1636fdaef7189dd9055c7d59950a8940a12f2293956446ec3c109fd82 com/google/zxing/core/3.5.3/core-3.5.3.jar
fetch bcprov.jar 048f19e51557d7c08ae9de683cf5ce2b32fda49304afa968ec3737850e228c54 org/bouncycastle/bcprov-jdk15to18/1.83/bcprov-jdk15to18-1.83.jar
fetch bcpkix.jar 2d0b476e7c2fd8e75a622f287bf2e386b793720e4172eecc4274cf0b84e95197 org/bouncycastle/bcpkix-jdk15to18/1.83/bcpkix-jdk15to18-1.83.jar
fetch bcutil.jar e3463d037577f1639a618c5140e021965fb5b1be5a57091571a519647b5c2d92 org/bouncycastle/bcutil-jdk15to18/1.83/bcutil-jdk15to18-1.83.jar
unzip -oq deps/box.aar -d deps/box
rm -rf cls qa dex own qdex host
mkdir cls qa dex own qdex host
javac8(){
    java -m jdk.compiler/com.sun.tools.javac.Main -encoding UTF-8 -source 8 -target 8 -Xlint:-options -bootclasspath "$a:$b/core-lambda-stubs.jar" "$@"
}
java -m jdk.compiler/com.sun.tools.javac.Main -d host "$src/src/il/co/omers/pdf/LayoutPlan.java" "$src/tests/LayoutTest.java"
java -cp host il.co.omers.pdf.LayoutTest
"$b/aapt2" compile --dir "$src/res" -o res.zip
"$b/aapt2" link -I "$a" --manifest "$src/AndroidManifest.xml" -o base.apk -A deps/box/assets -A "$src/assets" res.zip
javac8 -classpath "deps/box/classes.jar:deps/qr.jar" -d cls $(find ../src -name '*.java')
"$b/d8" --release --lib "$a" --min-api 26 --output dex deps/box/classes.jar deps/qr.jar deps/bc*.jar
"$b/d8" --release --min-api 26 --lib "$a" --classpath deps/box/classes.jar --classpath deps/qr.jar --output own $(find cls -name '*.class')
cp dex/classes.dex own/classes2.dex
zip -0qj base.apk own/*.dex
if [ -z "${KEYSTORE:-}" ]; then
    KEYSTORE="$PWD/dev.p12"
    PASS_FILE="$PWD/dev.pass"
    if [ ! -f "$KEYSTORE" ]; then
        umask 077
        openssl rand -hex 24 > "$PASS_FILE"
        keytool -genkeypair -keystore "$KEYSTORE" -storepass:file "$PASS_FILE" -alias reader -keyalg RSA -keysize 3072 -validity 10000 -dname "CN=Local PDFEditorHE testing"
    fi
fi
sign(){
    "$b/zipalign" -p -f 4 "$1" aligned.apk
    "$b/apksigner" sign --ks "$KEYSTORE" --ks-pass "file:$PASS_FILE" --out "$2" aligned.apk
    "$b/apksigner" verify --verbose "$2"
}
sign base.apk PDFEditorHE.apk
if [ "${1:-}" = test ]; then
    "$b/aapt2" link -I "$a" --manifest "$src/tests/AndroidManifest.xml" -o q.apk
    javac8 -classpath "deps/box/classes.jar:deps/qr.jar:cls" -d qa "$src/tests/RuntimeTest.java"
    "$b/d8" --release --min-api 26 --lib "$a" --classpath deps/box/classes.jar --classpath cls --output qdex $(find qa -name '*.class')
    zip -qj q.apk qdex/classes.dex
    sign q.apk test.apk
fi
