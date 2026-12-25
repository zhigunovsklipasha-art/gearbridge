@echo off
chcp 65001 >nul
REM ============================================================
REM  Установка приложения "Мост" на Samsung Gear S3 по Wi-Fi
REM
REM  Перед запуском на часах:
REM    Settings - Gear info - Debugging  ->  ВКЛ
REM    Settings - Connections - Wi-Fi     ->  та же сеть, что и у ПК
REM
REM  Скрипт спросит IP часов, подключится и поставит приложение.
REM ============================================================

set SDB=D:\dev\tizen-studio\data\tools\sdb.exe
set WGT1=%~dp0gearbridge-1.0-signed.wgt
set WGT2=%~dp0build\gearbridge-1.0-signed.wgt
set WGT=%WGT1%
if not exist "%WGT%" set WGT=%WGT2%

echo.
if not exist "%SDB%" (
  echo НЕТ SDB: %SDB%
  echo Установите Tizen Studio CLI или распакуйте SDB в эту папку.
  pause
  exit /b 1
)
if not exist "%WGT%" (
  echo НЕТ ПАКЕТА: %WGT%
  pause
  exit /b 1
)

set WATCHIP=%~1
if "%WATCHIP%"=="" (
  set /p WATCHIP=Введите IP-адрес часов (например 192.168.2.50): 
)
if "%WATCHIP%"=="" (
  echo IP не введён.
  pause
  exit /b 1
)

echo.
echo [1/4] Подключаюсь к часам %WATCHIP% ...
"%SDB%" connect %WATCHIP%:26101
if errorlevel 1 (
  echo НЕ УДАЛОСЬ ПОДКЛЮЧИТЬСЯ.
  echo Проверьте: часы и ПК в одной сети, Debugging включён,
  echo и на часах подтвердите запрос ключа (галочка).
  pause
  exit /b 1
)

echo.
echo [2/4] Вижу устройства:
"%SDB%" devices

echo.
echo [3/4] Ставлю приложение "Мост" ...
"%SDB%" install "%WGT%"
if errorlevel 1 (
  echo.
  echo Обычная установка не прошла - пробую запасной путь (mount-install) ...
  "%SDB%" push "%WGT%" /opt/usr/home/owner/apps_rw/tmp/gearbridge.wgt
  "%SDB%" shell pkgcmd -i -w -t wgt -p /opt/usr/home/owner/apps_rw/tmp/gearbridge.wgt
)

echo.
echo [4/4] Проверяю, установлено ли приложение:
"%SDB%" shell pkgcmd list | findstr /i gearbridge

echo.
echo Готово. Приложение "Мост" должно появиться в списке приложений часов.
echo Откройте его на часах и укажите "Адрес для часов" из настроек телефона.
echo.
pause
