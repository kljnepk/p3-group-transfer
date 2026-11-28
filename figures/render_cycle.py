"""Render the recorded port compatibility matrix. Optional dependency: Matplotlib."""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

INK = "#193447"
TEAL = "#086B66"
MINT = "#D9EEEA"
GREY = "#EAF0F3"


def render():
    root = Path(__file__).resolve().parents[1]
    data = json.loads((root / "evidence/cycle.json").read_text())
    selected = {(s, t) for s in data["source_ports"] for t in data["target_ports"]}
    fig = plt.figure(figsize=(6.0, 3.25), facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, 6.0), ylim=(0, 3.25))
    ax.axis("off")
    def label(x, y, s, **kwargs):
        ax.text(x, y, s, va="center", fontfamily="DejaVu Sans", color=kwargs.pop("color", INK), **kwargs)
    x0, y0, dx, dy = 1.02, 0.36, 0.69, 0.63
    label(.34, 2.97, "Sorter exits × buffer entries", fontsize=14.5, weight="bold")
    for col in range(3):
        label(x0+(col+.5)*dx, 2.55, f"T{col+1}", ha="center", fontsize=10.4, weight="bold")
    for i, row in enumerate(data["compatible"], 1):
        y = y0+(3-i)*dy
        label(.80, y+dy/2, f"S{i}", ha="right", fontsize=10.4, weight="bold")
        for j, ok in enumerate(row, 1):
            chosen = (i,j) in selected
            x = x0+(j-1)*dx
            color = TEAL if chosen else (MINT if ok else GREY)
            ax.add_patch(Rectangle((x,y),dx-.025,dy-.025,facecolor=color,edgecolor="none"))
            label(x+dx/2, y+dy/2, "✓" if ok else "×", ha="center", fontsize=17,
                  color="white" if chosen else (TEAL if ok else "#546573"))
    ax.plot([3.43, 3.43], [.39,2.62], color=GREY, linewidth=1.7)
    src = " + ".join("S"+str(i) for i in data["source_ports"])
    dst = " + ".join("T"+str(i) for i in data["target_ports"])
    label(3.72,2.39, f"{src}  →  {dst}", fontsize=15, weight="bold")
    label(3.72,1.95, f"{data['delivered']} units transferred", fontsize=11, color=TEAL, weight="bold")
    for k, (color, mark, text) in enumerate(((TEAL,"✓","Selected pair"),(MINT,"✓","Also compatible"),(GREY,"×","Incompatible"))):
        y=1.42-.4*k
        ax.add_patch(Rectangle((3.72,y-.105),.23,.22,facecolor=color,edgecolor="none"))
        label(3.835,y,mark,ha="center",fontsize=9,color="white" if k==0 else INK)
        label(4.09,y,text,fontsize=10)
    fig.savefig(root/"figures/cycle.png", dpi=150, metadata={"Software":"P3 Group Transfer"})
    plt.close(fig)


if __name__ == "__main__":
    render()
