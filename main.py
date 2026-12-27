name: Build Art of War APK and EXE

on:
  push:
    branches: [ main ]
  workflow_dispatch:

jobs:
  build-android:
    runs-on: ubuntu-22.04
    steps:
      - uses: actions/checkout@v4
      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.10'
      - name: Install Buildozer and Dependencies
        run: |
          sudo apt-get update
          sudo apt-get install -y build-essential git zip unzip openjdk-17-jdk python3-pip autoconf libtool pkg-config zlib1g-dev libncurses5-dev libncursesw5-dev libtinfo5 cmake libffi-dev libssl-dev
          pip3 install --upgrade pip
          pip3 install buildozer==1.5.0 cython==0.29.33 virtualenv
      - name: Build APK
        run: buildozer -v android debug
      - name: Upload APK
        uses: actions/upload-artifact@v4
        with:
          name: art-of-war-apk
          path: bin/*.apk

  build-exe:
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@v4
      - name: Set up Python 3.10
        uses: actions/setup-python@v5
        with:
          python-version: '3.10'
      - name: Install Kivy and PyInstaller
        run: |
          python -m pip install --upgrade pip
          pip install kivy[base]==2.3.0 pyinstaller
      - name: Build Windows EXE
        run: pyinstaller --onefile --windowed --name "ArtOfWar" main.py
      - name: Upload EXE
        uses: actions/upload-artifact@v4
        with:
          name: art-of-war-exe
          path: dist/ArtOfWar.exe
          
