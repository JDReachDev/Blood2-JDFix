@echo off
title Blood2-JDFix - Enemy aim settings
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0files\install.ps1" -AimOnly %*
