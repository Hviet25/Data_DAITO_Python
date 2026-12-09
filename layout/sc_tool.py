from tabs.sc_order_search import ScOrderSearchTab
from tabs.sc_supplier_count import ScSupplierCountTab

# Every tool here also needs a row in layout/sidebar.py (GROUPS)
SC_TOOLS = {
    "order_supplier": ScOrderSearchTab,
    "supplier_count": ScSupplierCountTab,
}
