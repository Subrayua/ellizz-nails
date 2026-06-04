@echo off
title Ellizz.Nails — WhatsApp Bot
color 5F
echo.
echo  ==========================================
echo   Ellizz.Nails ^| WhatsApp Bot
echo  ==========================================
echo.
cd /d C:\Users\Roman\Documents\nails_whatsapp

:: Перевірка node_modules
if not exist node_modules (
    echo  [!] Встановлення залежностей...
    npm install
    echo.
)

echo  [*] Запуск бота...
echo  [*] Скануйте QR-код у WhatsApp (перший запуск)
echo  [*] Ctrl+C для зупинки
echo.
node bot.js

pause
