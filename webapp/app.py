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
]
st.navigation(pages).run()
