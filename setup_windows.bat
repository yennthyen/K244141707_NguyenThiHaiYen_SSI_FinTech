@echo off
REM Chay MOT LAN. (1) khong cho may ngu khi cam dien/pin, (2) dat lich tu chay luc 08:45 T2-T6.
REM Nap dong may (lid) van co the lam may ngu: vao Control Panel > Power Options > "Choose what closing the lid does" > Do nothing.
cd /d "%~dp0"
powercfg /change standby-timeout-ac 0
powercfg /change standby-timeout-dc 0
powercfg /change hibernate-timeout-ac 0
powercfg /change hibernate-timeout-dc 0
powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
powercfg /setdcvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
powercfg /setactive SCHEME_CURRENT
schtasks /Create /TN "SSI Recorder" /TR "\"%~dp0run_recorder.bat\"" /SC WEEKLY /D MON,TUE,WED,THU,FRI /ST 08:45 /F
echo.
echo Xong. Kiem tra: Task Scheduler > "SSI Recorder" > Properties > Settings: tick "Run task as soon as possible after a scheduled start is missed".
pause
