"""Entry point: python -m streamlit run webapp/app.py"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st

st.set_page_config(page_title="Mine-to-Chemistry twin", page_icon=":material/conveyor_belt:", layout="wide")

pages = [
    st.Page("views/chain.py", title="Chain", icon=":material/account_tree:", default=True),
    st.Page("views/component.py", title="Components", icon=":material/tune:"),
    st.Page("views/client_requests.py", title="Client requests", icon=":material/request_quote:"),
    st.Page("views/cs_model.py", title="Cs model", icon=":material/experiment:"),
    st.Page("views/configure.py", title="Configure the chain", icon=":material/build:"),
    st.Page("views/bench.py", title="Test bench", icon=":material/science:"),
    st.Page("views/trace.py", title="Lot trace", icon=":material/timeline:"),
    st.Page("views/parameters.py", title="Parameters", icon=":material/table_view:"),
]
st.navigation(pages).run()
