@echo off
setlocal EnableExtensions EnableDelayedExpansion
title Project Realme Pad - XOS 16.3 (Android 16) Flasher (RMP2102 LTE / RMP2103 Wi-Fi)
cd /d "%~dp0"

echo ====================================================================
echo   Project Realme Pad - XOS 16.3 (Android 16) Flasher
echo   TARGET MODEL: RMP2102 (LTE / 4G)  (oppo8786)
echo ====================================================================
echo.
echo   [!] FIRST-TIME USERS MUST CHOOSE [1] FULL CLEAN FLASH (includes
echo       matching Stock Android 11 base + permanent TWRP + format data).
echo   [!] Returning XOS 16.3 users can choose [2] DIRTY FLASH to update
echo       system + product WITHOUT losing personal data/apps.
echo   [!] NEVER touches: preloader, nvram, nvdata, nvcfg, proinfo, persist
echo.

:: --- Locate fastboot.exe / adb.exe ---
set "FB="
where fastboot >nul 2>&1 && set "FB=fastboot"
if not defined FB if exist "%~dp0fastboot.exe" set "FB=%~dp0fastboot.exe"
if not defined FB if exist "%~dp0platform-tools\fastboot.exe" set "FB=%~dp0platform-tools\fastboot.exe"
if not defined FB (
    echo [ERROR] fastboot.exe not found! Install Android Platform-Tools or place it here.
    goto :fail
)

set "ADB="
where adb >nul 2>&1 && set "ADB=adb"
if not defined ADB if exist "%~dp0adb.exe" set "ADB=%~dp0adb.exe"
if not defined ADB if exist "%~dp0platform-tools\adb.exe" set "ADB=%~dp0platform-tools\adb.exe"

:: --- Check Port ROM images ---
set "SYS_IMG=%~dp0system.img"
set "PROD_IMG=%~dp0product.img"
set "VEND_IMG="
if exist "%~dp0vendor_RMP2102_LTE_ONLY.img" set "VEND_IMG=%~dp0vendor_RMP2102_LTE_ONLY.img"
if not defined VEND_IMG if exist "%~dp0vendor.img" set "VEND_IMG=%~dp0vendor.img"

if not exist "%SYS_IMG%" ( echo [ERROR] system.img not found in: %~dp0 & goto :fail )
if not exist "%PROD_IMG%" ( echo [ERROR] product.img not found in: %~dp0 & goto :fail )

echo Select flash mode:
echo   [1] FULL Clean Flash  (FIRST TIME: Stock A11 Base + TWRP + XOS 16.3 + Format Data)
echo   [2] DIRTY Flash       (UPDATE ONLY: system + product, KEEPS your data/apps!)
echo   [3] Port Only Clean   (Already on matching A11 base + fixed TWRP; wipes data)
set /p MODE="Enter 1, 2, or 3: "
if not "%MODE%"=="1" if not "%MODE%"=="2" if not "%MODE%"=="3" ( echo [ERROR] Invalid choice. & goto :fail )

echo.
echo Select root option (separate APatch kernel-level root for Linux 4.14):
echo   [N] Non-Root  (Stock boot.img - recommended for banking/normal use)
echo   [R] Rooted    (APatch boot_root.img - KernelPatch e00; install APatch APK)
set /p ROOT_OPT="Enter N or R [N]: "
if not defined ROOT_OPT set "ROOT_OPT=N"
if /i not "%ROOT_OPT%"=="N" if /i not "%ROOT_OPT%"=="R" ( echo [ERROR] Invalid root choice. & goto :fail )

set "BOOT_IMG_NAME=boot.img"
if /i "%ROOT_OPT%"=="R" (
    set "BOOT_IMG_NAME=boot_root.img"
    echo.
    echo [INFO] APatch Root selected! Make sure firmware\boot_root.img is present.
    echo        After boot, install optional_tools\APatch_11307.apk and enter
    echo        the matching SuperKey (default test key: Rmp2102Test1 — change it
    echo        by re-patching stock boot.img inside APatch Manager for security!).
)

if "%MODE%"=="1" (
    if not defined VEND_IMG ( echo [ERROR] vendor_RMP2102_LTE_ONLY.img not found! & goto :fail )
    echo.
    echo ====================================================================
    echo  1. Checking Required RMP2102 Base Firmware Files...
    echo ====================================================================
    for %%F in (
        lk-verified.img
        tee-verified.img
        sspm-verified.img
        gz-verified.img
        scp-verified.img
        spmfw-verified.img
        dtbo-verified.img
        vbmeta.img
        vbmeta_system.img
        vbmeta_vendor.img
        twrp_fastbootd.img
        cache.img
        userdata.img
    ) do (
        call :find_fw "%%F"
        if not defined FW_PATH ( echo [ERROR] Missing required file: %%F & goto :fail )
    )
    call :find_fw "!BOOT_IMG_NAME!"
    if not defined FW_PATH ( echo [ERROR] Missing required boot image: !BOOT_IMG_NAME! & goto :fail )
    call :find_fw "md1img-verified.img"
    if not defined FW_PATH ( echo [ERROR] Missing md1img-verified.img & goto :fail )
    echo [OK] All required firmware + TWRP + !BOOT_IMG_NAME! files found.
)

if "%MODE%"=="3" (
    if not defined VEND_IMG ( echo [ERROR] vendor_RMP2102_LTE_ONLY.img not found! & goto :fail )
)

echo.
echo ====================================================================
echo  2. Checking Device Connection...
echo ====================================================================
if defined ADB (
    "%ADB%" devices >"%TEMP%\rmp_adb.txt" 2>&1
    findstr /r "device$ recovery$" "%TEMP%\rmp_adb.txt" >nul 2>&1
    if not errorlevel 1 (
        if "%MODE%"=="1" (
            echo [*] ADB device detected. Rebooting to bootloader...
            "%ADB%" reboot bootloader
        ) else (
            echo [*] ADB device detected. Rebooting to fastbootd...
            "%ADB%" reboot fastboot
        )
        timeout /t 10 /nobreak >nul
    )
    del "%TEMP%\rmp_adb.txt" >nul 2>&1
)

"%FB%" devices >"%TEMP%\rmp_fb.txt" 2>&1
findstr /i "fastboot" "%TEMP%\rmp_fb.txt" >nul 2>&1
if errorlevel 1 (
    del "%TEMP%\rmp_fb.txt" >nul 2>&1
    echo [ERROR] No device detected in fastboot/fastbootd!
    goto :fail
)
type "%TEMP%\rmp_fb.txt"
del "%TEMP%\rmp_fb.txt" >nul 2>&1

call :check_userspace
echo [*] Current mode: is-userspace = !IS_USERSPACE!

if "%MODE%"=="1" (
    if /i "!IS_USERSPACE!"=="yes" (
        "%FB%" reboot bootloader
        timeout /t 10 /nobreak >nul
        call :check_userspace
    )
    if /i not "!IS_USERSPACE!"=="no" ( echo [ERROR] Device is NOT in bootloader mode! & goto :fail )

    "%FB%" getvar product >"%TEMP%\rmp_prod.txt" 2>&1
    type "%TEMP%\rmp_prod.txt"
    findstr /i /c:"oppo8786_wlan" "%TEMP%\rmp_prod.txt" >nul 2>&1
    if not errorlevel 1 ( del "%TEMP%\rmp_prod.txt" >nul 2>&1 & echo [ERROR] This tablet is RMP2103 Wi-Fi! Use flash_RMP2103_WIFI.bat instead. & goto :fail )
    del "%TEMP%\rmp_prod.txt" >nul 2>&1

    "%FB%" getvar unlocked >"%TEMP%\rmp_unl.txt" 2>&1
    findstr /i /c:"unlocked: yes" "%TEMP%\rmp_unl.txt" >nul 2>&1
    if errorlevel 1 (
        type "%TEMP%\rmp_unl.txt"
        del "%TEMP%\rmp_unl.txt" >nul 2>&1
        echo [ERROR] Bootloader is NOT unlocked!
        goto :fail
    )
    del "%TEMP%\rmp_unl.txt" >nul 2>&1

    set /p GO="ERASE ALL DATA and FULL flash RMP2102 Base + TWRP + XOS 16.3 [!BOOT_IMG_NAME!]? [Y/N]: "
    if /i not "%GO%"=="Y" exit /b 0

    call :flash_fw lk lk-verified.img || goto :fail
    call :flash_fw lk2 lk-verified.img || goto :fail
    call :flash_fw tee1 tee-verified.img || goto :fail
    call :flash_fw tee2 tee-verified.img || goto :fail
    call :flash_fw sspm_1 sspm-verified.img || goto :fail
    call :flash_fw sspm_2 sspm-verified.img || goto :fail
    call :flash_fw gz1 gz-verified.img || goto :fail
    call :flash_fw gz2 gz-verified.img || goto :fail
    call :flash_fw scp1 scp-verified.img || goto :fail
    call :flash_fw scp2 scp-verified.img || goto :fail
    call :flash_fw spmfw spmfw-verified.img || goto :fail
    call :flash_fw md1img md1img-verified.img || goto :fail
    call :flash_fw boot !BOOT_IMG_NAME! || goto :fail
    call :flash_fw dtbo dtbo-verified.img || goto :fail
    call :flash_fw recovery twrp_fastbootd.img || goto :fail
    call :flash_vbmeta vbmeta vbmeta.img || goto :fail
    call :flash_vbmeta vbmeta_system vbmeta_system.img || goto :fail
    call :flash_vbmeta vbmeta_vendor vbmeta_vendor.img || goto :fail

    "%FB%" reboot fastboot
    set /a RETRIES=0
    :wait_fbd
    timeout /t 4 /nobreak >nul
    call :check_userspace
    if /i "!IS_USERSPACE!"=="yes" goto :fbd_ready
    set /a RETRIES+=1
    if !RETRIES! LSS 8 goto :wait_fbd
    echo [!] If the tablet is in TWRP menu, tap: Reboot -^> Fastboot
    pause
    call :check_userspace
    if /i not "!IS_USERSPACE!"=="yes" ( echo [ERROR] Still not in fastbootd! & goto :fail )
    :fbd_ready
) else (
    if /i "!IS_USERSPACE!"=="no" (
        "%FB%" reboot fastboot
        timeout /t 12 /nobreak >nul
        call :check_userspace
    )
    if /i not "!IS_USERSPACE!"=="yes" ( echo [ERROR] Not in fastbootd! & goto :fail )
    if "%MODE%"=="2" (
        set /p GO="DIRTY FLASH system + product (+ !BOOT_IMG_NAME!) WITHOUT wiping data? [Y/N]: "
    ) else (
        set /p GO="PORT ONLY CLEAN FLASH (WILL WIPE DATA) on RMP2102 [!BOOT_IMG_NAME!]? [Y/N]: "
    )
    if /i not "%GO%"=="Y" exit /b 0
    call :find_fw "!BOOT_IMG_NAME!"
    if defined FW_PATH (
        echo [*] Flashing boot ^<- !BOOT_IMG_NAME!
        "%FB%" flash boot "!FW_PATH!" || goto :fail
    )
)

echo.
echo ====================================================================
echo  3. Flashing XOS 16.3 Partitions
echo ====================================================================
if "%MODE%"=="2" (
    echo [*] DIRTY FLASH: Keeping vendor and userdata untouched!
    echo [*] Flashing product.img...
    "%FB%" flash product "%PROD_IMG%" || goto :fail
    echo [*] Flashing system.img (4-5 min, do NOT unplug USB)...
    "%FB%" flash system "%SYS_IMG%" || goto :fail
    echo.
    echo [DONE] Dirty flash complete! Rebooting (data kept)...
    "%FB%" reboot || goto :fail
    pause
    exit /b 0
)

echo [*] Flashing vendor ^<- %VEND_IMG%
"%FB%" flash vendor "%VEND_IMG%" || goto :fail
"%FB%" delete-logical-partition product
"%FB%" delete-logical-partition system
"%FB%" create-logical-partition product 1 || goto :fail
"%FB%" create-logical-partition system 1 || goto :fail
echo [*] Flashing product.img...
"%FB%" flash product "%PROD_IMG%" || goto :fail
echo [*] Flashing system.img (4-5 min, do NOT unplug USB)...
"%FB%" flash system "%SYS_IMG%" || goto :fail

echo.
echo ====================================================================
echo  4. Clean Wipe (md_udc / metadata / cache / userdata)
echo ====================================================================
"%FB%" erase md_udc
"%FB%" erase metadata
call :find_fw "cache.img"
if defined FW_PATH "%FB%" flash cache "!FW_PATH!"
call :find_fw "userdata.img"
if defined FW_PATH (
    "%FB%" flash userdata "!FW_PATH!" || goto :fail
) else (
    "%FB%" -w
)

echo.
echo [SUCCESS] First boot takes 3-6 minutes. Rebooting...
"%FB%" reboot || goto :fail
pause
exit /b 0

:find_fw
set "FW_PATH="
if exist "%~dp0firmware\%~1" ( set "FW_PATH=%~dp0firmware\%~1" & exit /b 0 )
if exist "%~dp0%~1" ( set "FW_PATH=%~dp0%~1" & exit /b 0 )
exit /b 1

:flash_fw
call :find_fw "%~2"
if not defined FW_PATH ( echo [ERROR] Missing %~2 & exit /b 1 )
echo [*] Flashing %~1 ^<- %~2
"%FB%" flash %~1 "!FW_PATH!"
exit /b %errorlevel%

:flash_vbmeta
call :find_fw "%~2"
if not defined FW_PATH ( echo [ERROR] Missing %~2 & exit /b 1 )
echo [*] Flashing %~1 (AVB off) ^<- %~2
"%FB%" --disable-verity --disable-verification flash %~1 "!FW_PATH!"
exit /b %errorlevel%

:check_userspace
set "IS_USERSPACE=unknown"
"%FB%" getvar is-userspace >"%TEMP%\rmp_us.txt" 2>&1
findstr /i /c:"is-userspace: yes" "%TEMP%\rmp_us.txt" >nul 2>&1 && set "IS_USERSPACE=yes"
findstr /i /c:"is-userspace: no"  "%TEMP%\rmp_us.txt" >nul 2>&1 && set "IS_USERSPACE=no"
del "%TEMP%\rmp_us.txt" >nul 2>&1
exit /b 0

:fail
echo.
echo [ABORTED] Flash did NOT complete. Read the error above before rebooting.
pause
exit /b 1
