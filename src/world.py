"""Offline Plotly map. Data comes exclusively from the cleaned harvest table."""
import json
import streamlit as st
from plotly.offline import get_plotlyjs
from .preprocessing import ROOT, TARGET

ASSETS = ROOT / "assets"


def world(data):
    crop = st.selectbox("Crop", sorted(data.Item.unique()), key="world_crop")
    selected = data[data.Item == crop]
    codes = json.loads((ASSETS / "areas.json").read_text(encoding="utf-8-sig"))
    values = selected.pivot(index="Year", columns="Area", values=TARGET) / 10000
    if any(name not in codes for name in values.columns):
        raise ValueError("Add missing country codes to assets/areas.json.")
    st.caption("Recorded yield in tonnes/ha · Grey means no observation. Playback skips missing years.")
    # Include both geography and Plotly locally for offline presentations.
    resolution = 50 if (ASSETS / "world_50m.json").exists() else 110
    if resolution == 110:
        st.warning("Simplified map. Some small islands are visible only in the table.")
    topo = (ASSETS / f"world_{resolution}m.json").read_text(encoding="utf8")
    html = """<!doctype html><meta charset="utf-8"><style>
    body{margin:0;background:#103b2c;color:#f2fff7;font:16px system-ui}
    #map{height:405px}section{display:flex;align-items:center;gap:16px;padding:12px}
    button{background:#b8ff65;color:#071b14;font-weight:bold;border:0;padding:11px 17px;border-radius:10px}
    input{flex:1;accent-color:#00d68f;min-width:50px}output{font-size:23px}
    </style><section><button id="play">Play</button><input type="range" min="0" value="0"
    aria-label="Harvest year" id="slider"><output id="year"></output></section><div id="map"></div>"""
    html += "<script>" + get_plotlyjs() + "</script><script>"
    html += "window.PlotlyGeoAssets={topojson:{world_" + str(resolution) + "m:" + topo + "}};"
    html += "const rows=" + values.to_json(orient="split") + ";"
    html += "const codes=" + json.dumps([codes[c] for c in values.columns]) + ";"
    html += """
    const slider=document.querySelector('#slider'), play=document.querySelector('#play'),
          year=document.querySelector('#year'), map=document.querySelector('#map');
    slider.max=rows.index.length-1;
    year.textContent=rows.index[0];
    const trace={type:'choropleth',locations:codes,text:rows.columns,z:rows.data[0],
      zmin:0,zmax:Math.max(...rows.data.flat()),colorscale:[[0,'#176b4a'],[.5,'#00d68f'],[1,'#dfff72']],
      marker:{line:{color:'#071b14',width:.5}},colorbar:{title:{text:'t/ha'},thickness:14},
      hovertemplate:'%{text}<br>%{z:.3f} tonnes/ha<extra></extra>'};
    Plotly.newPlot(map,[trace],{margin:{t:0,b:0,l:5,r:5},font:{color:'#f2fff7',size:15},
      paper_bgcolor:'#103b2c',geo:{resolution:50,projection:{type:'natural earth'},
      showland:true,landcolor:'#627870',showcoastlines:false,showframe:false,bgcolor:'#103b2c'}},
      {responsive:true,displayModeBar:false});
    let timer;
    function stop(){clearInterval(timer);timer=null;play.textContent='Play'}
    function select(i){
      slider.value=i;year.textContent=rows.index[i];
      Plotly.restyle(map,{z:[rows.data[i]]},[0]);
    }
    slider.oninput=()=>{stop();select(+slider.value)};
    play.onclick=()=>{
      if(timer){stop();return}
      if(slider.value===slider.max)select(0);
      play.textContent='Pause';
      timer=setInterval(()=>{select(+slider.value+1);if(slider.value===slider.max)stop()},
        matchMedia('(prefers-reduced-motion: reduce)').matches?2000:1050);
    };
    play.disabled=rows.index.length<2;
    </script>"""
    st.iframe(html.replace("resolution:50", f"resolution:{resolution}"), height=485)
    with st.expander("View recorded yields"):
        st.dataframe(values.rename(index=str).style.format("{:.3f}", na_rep="—"))
