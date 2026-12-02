@echo off
title Blood2-JDFpsFix - Uninstall
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0files\uninstall.ps1" %*
