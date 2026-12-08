import os
import json

appdata = os.environ.get("APPDATA", "")
vscode_dir = os.path.join(appdata, "Code", "User")
settings_path = os.path.join(vscode_dir, "settings.json")

if not os.path.exists(vscode_dir):
    os.makedirs(vscode_dir)

data = {}
if os.path.exists(settings_path):
    try:
        with open(settings_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}

data["files.autoSave"] = "afterDelay"
data["files.autoSaveDelay"] = 1000
data["terminal.integrated.persistentSessionReviveProcess"] = "onExitAndWindowClose"
data["window.restoreWindows"] = "all"

with open(settings_path, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=4)

print("✅ Настройки VS Code успешно обновлены:")
print("   1. Автосохранение файлов через 1 сек (afterDelay)")
print("   2. Восстановление всех подписанных вкладок терминала после перезагрузки")
print("   3. Восстановление всех открытых окон VS Code (window.restoreWindows = all)")
