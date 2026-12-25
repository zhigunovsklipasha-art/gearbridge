@echo off
chcp 65001 >nul
REM ============================================================
REM  Установка приложения "Мост" на Samsung Gear S3 по Wi-Fi
REM  Требуется: на часах включены Debugging и Wi-Fi (та же сеть, что и у ПК)
REM  Использование:  УСТАНОВИТЬ-НА-ЧАСЫ.bat 192.168.2.50
REM ============================================================

set SDB=D:\dev\tizen-studio\data\tools\sdb.exe
set WGT=%~dp0build\gearbridge-1.0-signed.wgt

if "%~1"=="" (
  echo.
  echo Укажите IP-адрес часов, например:
  echo    УСТАНОВИТЬ-НА-ЧАСЫ.bat 192.168.2.50
  echo.
  echo IP смотрите на часах: Settings - Connections - Wi-Fi - ваша сеть
  echo.
  pause
  exit /b 1
)

set WATCHIP=%~1
echo.
echo [1/4] Подключаюсь к часам %WATCHIP% ...
"%SDB%" connect %WATCHIP%:26101
if errorlevel 1 (
  echo НЕ УДАЛОСЬ ПОДКЛЮЧИТЬСЯ.
  echo Проверьте: часы и ПК в одной сети, Debugging включён, на часах подтвердите запрос ключа.
  pause
  exit /b 1
)

echo.
echo [2/4] Список устройств:
"%SDB%" devices

echo.
echo [3/4] Ставлю приложение "Мост" ...
"%SDB%" install "%WGT%"
if errorlevel 1 (
  echo.
  echo Обычная установка не прошла. Пробую запасной путь (mount-install) ...
  "%SDB%" push "%WGT%" /opt/usr/home/owner/apps_rw/tmp/gearbridge.wgt
  "%SDB%" shell pkgcmd -i -w -t wgt -p /opt/usr/home/owner/apps_rw/tmp/gearbridge.wgt
)

echo.
echo [4/4] Проверяю, установлено ли приложение:
"%SDB%" shell pkgcmd list | findstr /i gearbridge

echo.
echo Готово. Приложение "Мост" должно появиться в списке приложений часов.
echo Откройте его на часах, в настройках укажите адрес телефона (вкладка "Настройки" в приложении на телефоне).
echo.
pause
