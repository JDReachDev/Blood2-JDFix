@echo off
title Blood2-JDFix - Uninstall
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0files\uninstall.ps1" %*
