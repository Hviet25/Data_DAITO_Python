from tabs.keppinhanbai import KeppinHanbaiTab
from tabs.rakuten_url import RakutenTab
from tabs.idaten_tool import IdatenTab
from tabs.rinrei_check import RinreiCheckTab
from tabs.yamato_tool import YamatoTab

# Every tool here also needs a row in layout/sidebar.py (GROUPS)
TASK_TOOLS = {
    "idaten": IdatenTab,
    "keppin_hanbai": KeppinHanbaiTab,
    "rakuten": RakutenTab,
    "rinrei": RinreiCheckTab,
    "yamato": YamatoTab,
}
