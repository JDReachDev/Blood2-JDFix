@echo off
title Blood2-JDFpsFix - Disinstallazione
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0files\uninstall.ps1" %*
