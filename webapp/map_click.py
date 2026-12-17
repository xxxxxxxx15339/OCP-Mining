"""The chain map on the page: a click, Enter or Space on a part opens its details."""

from __future__ import annotations

import streamlit as st

CSS = """
.node { cursor: pointer; outline: none; }
.node .frame { transition: stroke-opacity .12s; }
.node:hover .frame, .node:focus-visible .frame { stroke-opacity: 1; stroke-width: 2.2; }
.node.on .frame { stroke: #2387a8; stroke-opacity: 1; stroke-width: 3; }
"""

JS = """
export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  const box = parentElement.querySelector('.chain-map');
  const focused = box.contains(document.activeElement) ? document.activeElement.dataset.node : null;
  box.innerHTML = data.svg;  // text in the drawing is escaped by webapp/chain_map.py
  const of = (event) => event.target.closest('[data-node]');
  box.onclick = (event) => { const g = of(event); if (g) setTriggerValue('node', g.dataset.node); };
  box.onkeydown = (event) => {
    const g = of(event);
    if (g && (event.key === 'Enter' || event.key === ' ')) { event.preventDefault(); setTriggerValue('node', g.dataset.node); }
  };
  if (focused) box.querySelector(`[data-node="${CSS.escape(focused)}"]`)?.focus({ preventScroll: true });
}
"""

_component = st.components.v2.component("chain_map", html='<div class="chain-map"></div>', css=CSS, js=JS,
                                        isolate_styles=False)


def chain_map(svg: str) -> None:
    """Draws the map. The part clicked goes to st.session_state["node"]."""
    def clicked() -> None:
        node = getattr(st.session_state["chain.map"], "node", None)
        if node:
            st.session_state["node"] = node

    _component(data={"svg": svg}, key="chain.map", on_node_change=clicked)
