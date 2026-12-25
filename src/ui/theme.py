"""Shared branding, navigation and offline account artwork."""
from base64 import b64encode
from html import escape
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
BRAND = """
<div class="ye-brand">
<svg viewBox="0 0 48 48" width="46" height="46" aria-hidden="true">
<rect width="48" height="48" rx="14" fill="#e8f1e5"/>
<circle cx="24" cy="12" r="5" fill="#d8ad60"/>
<path fill="#176b4a" d="M23 32Q8 31 7 15Q23 16 23 32M25 31Q25 15 41 13Q41 28 25 31"/>
<path fill="none" stroke="#103d2e" stroke-width="3" stroke-linecap="round" d="M10 37Q23 29 38 37"/>
</svg>
<div>YIELD EXPLORER<small>Agriculture Smart Prediction</small></div></div>"""


logo = BRAND[BRAND.index("<svg"):BRAND.index("</svg>")+6]
svg = logo.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ')
BRAND = BRAND.replace(logo, '<img width="46" alt="" src="data:image/svg+xml;base64,' +
                      b64encode(svg.encode()).decode() + '">')


def apply():
    css = Path(__file__).with_name("styles.css").read_text(encoding="utf-8-sig")
    st.html(f"<style>{css}</style>")
    if "opened" not in st.session_state:
        st.session_state.opened = True
        st.html("""<div class="opening"><div>🌱 AgriVision AI</div>
            <strong>The Future of Smart Farming</strong><p>Predict. Analyze. Grow.</p>
            <small>INTELLIGENT AGRICULTURE • MACHINE LEARNING</small></div>""")


def navigation(user, pages, logout, data):
    name = user["name"]
    initials = "".join(word[0] for word in name.split()[:2]).upper()
    with st.sidebar:
        st.html(BRAND + f"""<div class="ye-person"><span>{escape(initials)}</span>
                <div><small>Signed in as</small>{escape(name)}</div></div>
                <div class="ye-label">Workspace</div>""")
        icons = "".join(
            f'[data-testid="stSidebar"] [role="radiogroup"] >div:nth-child({i}) label::before'
            f'{{content:"{icon}"}}' for i, (icon, _) in enumerate(pages.values(), 1))
        st.html(f"<style>{icons}</style>")
        page = st.radio("Workspace", list(pages), label_visibility="collapsed", width="stretch")
        with st.container(key="navfoot"):
            st.button("Logout", icon=":material/logout:", on_click=logout, width="stretch")
            st.html(f'<div class="ye-version">v1.0 &nbsp; · &nbsp; {data.Year.min()}–{data.Year.max()}'
                    f' &nbsp; · &nbsp; {len(data):,} harvests</div>')
    return page


def header(page, icon):
    st.html('<div class="ye-label">Yield Explorer &nbsp; / &nbsp; Agriculture Smart Prediction System</div>')
    st.title(f":green[:material/{icon}:] {page}")


def account_hero():
    photo = ROOT / "assets/field.jpg"
    if photo.exists():
        with st.container(key="photo"):
            st.image(str(photo), width="stretch")
    st.html(f"""<div class="ye-field">{BRAND}
      <div class="ye-message">
        <div class="ye-rule"></div>
        <div class="ye-heading">Grow Smarter.<br><em>Predict Better.</em></div>
        <div class="ye-summary">Empowering agriculture through machine learning and intelligent crop yield prediction.</div>
      </div>
      <div class="ye-benefits"><span>Intelligent Prediction</span><span>Data-Driven Insights</span><span>Smarter Agriculture</span></div>
    </div>""")


def password_meter():
    # Static, local-only feedback. Only the form submission goes to the server.
    st.html("""
      <div class="ye-meter"><progress max="5" value="0" aria-label="Password strength"></progress>
      <div aria-live="polite"></div>Use 12–128 characters with uppercase, lowercase and a number.</div>
      <script>
      (() => {
        const input = document.querySelector('.st-key-account input[aria-label="Password"]');
        const meter = document.querySelector('.ye-meter');
        if (!input || !meter) return;
        function update() {
          const text = input.value;
          const score = [text.length >= 12, /[a-z]/.test(text), /[A-Z]/.test(text), /[0-9]/.test(text)]
            .filter(Boolean).length;
          const strong = score === 4 && text.length >= 16;
          meter.querySelector('progress').value = strong ? 5 : score;
          meter.querySelector('div').textContent = !text ? '' : strong ? 'Strong' :
            score === 4 ? 'Meets requirements' : 'Weak';
        }
        input.oninput = update;
        update();
      })();
      </script>""", unsafe_allow_javascript=True)


def home_banner(name, data, audit):
    stats = [("Total records", audit["records"]), ("Unique harvests", audit["harvests"]),
             ("Exact duplicates removed", audit["duplicates"]), ("Crops", data.Item.nunique()),
             ("Countries", data.Area.nunique()), ("Harvest years", data.Year.nunique())]
    tiles = "".join(f'<div class="stat">{label}<b data-count="{n}">{n:,}</b></div>' for label, n in stats)
    st.html(f"""<div class="hero"><div class="ye-label">AgriVision AI &nbsp; / &nbsp; {data.Year.min()}–{data.Year.max()}</div>
    <strong>Welcome, {escape(name)}</strong><div>Explore harvests, compare crops and test growing conditions.</div>
    <i></i></div><div class="stats">{tiles}</div>""")
    count_up()


def count_up():
    st.html("""<script>
    (() => {
      if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
      for (const node of document.querySelectorAll('[data-count]:not([data-started])')) {
        node.dataset.started = 'true';
        const start = performance.now(), n = Number(node.dataset.count);
        const digits = Number(node.dataset.digits || 0);
        const fmt = new Intl.NumberFormat('en-US',{minimumFractionDigits:digits,maximumFractionDigits:digits});
        function draw(t) {
          const f = Math.min(1, Math.max(0,(t-start)/800));
          node.textContent = fmt.format(n*(1-(1-f)**3));
          if (f<1 && node.isConnected) requestAnimationFrame(draw);
        }
        requestAnimationFrame(draw);
      }
    })();
    </script>""", unsafe_allow_javascript=True)


def gauge(value, peak, bounds, row):
    values = [row[field] for field in ("year", "rain", "pesticides", "temp")]
    outside = sum(not lo <= x <= hi for lo, x, hi in zip(bounds.loc["min"], values, bounds.loc["max"]))
    status = f"{outside} inputs outside training limits" if outside else "Within training limits"
    fill = value / max(peak, value, 1) * 100
    st.html(f"""<div class="dial-row">
      <div class="dial" style="--amount:{fill:.4f}%"><b data-count="{value/10000}" data-digits="4">{value/10000:.4f}</b>tonnes/ha</div>
      <div><strong>Historical peak · {peak:,.2f} hg/ha</strong>
      <div>{"Estimate exceeds historical peak" if value > peak else "Ring shows share of local peak"}</div>
      <div class="risk {"outside" if outside else ""}">Extrapolation risk · {status}</div>
      <small>Checks model inputs only. Crop failure risk is unknown.</small></div></div>""")
    count_up()
