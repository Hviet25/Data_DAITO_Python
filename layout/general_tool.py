from tabs.png_to_jpg import PngToJpgTab
from tabs.image_resize import ImageResizeTab
from tabs.count_and_missing_image import CountMissingImageTab
from tabs.copy_image import StringAndCopyTab
from tabs.ocr_converter import OcrConverterTab
from tabs.image_name_fixer import ImageNameFixerTab

# Every tool here also needs a row in layout/sidebar.py (GROUPS)
GENERAL_TOOLS = {
    "png": PngToJpgTab,
    "resize": ImageResizeTab,
    "missing": CountMissingImageTab,
    "copy": StringAndCopyTab,
    "ocr": OcrConverterTab,
    "name_fixer": ImageNameFixerTab,
}
