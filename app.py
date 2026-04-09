"""
╔══════════════════════════════════════════════════════════╗
║         2026 F1 DASHBOARD  ·  by f1position              ║
║  customtkinter · Jolpica API · Matplotlib · BeautifulSoup ║
╚══════════════════════════════════════════════════════════╝
"""

import threading
import webbrowser

import requests
from bs4 import BeautifulSoup
import customtkinter as ctk
import matplotlib
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from PIL import Image, ImageTk

matplotlib.use("TkAgg")

# ─── Global Appearance ───────────────────────────────────────────────────────
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# F1 Brand colours
F1_RED   = "#E8002D"
F1_DARK  = "#0A0A0A"
F1_PANEL = "#15151E"
F1_CARD  = "#1E1E2E"
F1_ACCENT= "#00D4FF"
F1_TEXT  = "#E0E0E0"
F1_MUTED = "#8A8A9A"

TEAM_COLORS = {
    "Mercedes":          "#00D2BE",
    "Red Bull":          "#3671C6",
    "Ferrari":           "#E8002D",
    "McLaren":           "#FF8000",
    "Aston Martin":      "#006F62",
    "Alpine":            "#FF87BC",
    "Williams":          "#64C4FF",
    "Racing Bulls":      "#6692FF",
    "Kick Sauber":       "#52E252",
    "Haas":              "#B6BABD",
}


# ─────────────────────────────────────────────────────────────────────────────
# DATA CLIENT
# ─────────────────────────────────────────────────────────────────────────────
class F1DataClient:
    """Fetches 2026 F1 data from the Jolpica Ergast-compatible API."""

    BASE = "https://api.jolpi.ca/ergast/f1"

    def _get(self, endpoint: str) -> dict:
        url = f"{self.BASE}/{endpoint}"
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        return resp.json()

    def constructor_standings(self) -> list[dict]:
        data = self._get("2026/constructorStandings.json")
        lists = data["MRData"]["StandingsTable"]["StandingsLists"]
        if not lists:
            return []
        return lists[0]["ConstructorStandings"]

    def driver_standings(self) -> list[dict]:
        data = self._get("2026/driverStandings.json")
        lists = data["MRData"]["StandingsTable"]["StandingsLists"]
        if not lists:
            return []
        return lists[0]["DriverStandings"]

    def drivers(self) -> list[dict]:
        data = self._get("2026/drivers.json")
        return data["MRData"]["DriverTable"]["Drivers"]

    def roster(self) -> dict[str, list[str]]:
        """Returns a dict of constructor → [driver names]."""
        data = self._get("2026/drivers.json")
        # We pair via the driver standings (includes constructor info)
        standings = self.driver_standings()
        roster: dict[str, list[str]] = {}
        for entry in standings:
            drv = entry["Driver"]
            name = f"{drv['givenName']} {drv['familyName']}"
            con = entry["Constructors"][0]["name"]
            roster.setdefault(con, []).append(name)
        return roster


# ─────────────────────────────────────────────────────────────────────────────
# NEWS SCRAPER
# ─────────────────────────────────────────────────────────────────────────────
class NewsScraper:
    """Scrapes F1 headlines from a public RSS feed."""

    RSS_FEEDS = [
        "https://www.motorsport.com/rss/f1/news/",
        "https://www.autosport.com/rss/f1/news/",
    ]

    def fetch(self) -> list[dict]:
        """Returns a list of {title, link, date} dicts."""
        articles = []
        for url in self.RSS_FEEDS:
            try:
                resp = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
                resp.raise_for_status()
                soup = BeautifulSoup(resp.content, "lxml-xml")
                items = soup.find_all("item")[:15]
                for item in items:
                    title = item.find("title")
                    link  = item.find("link")
                    date  = item.find("pubDate")
                    if title:
                        articles.append({
                            "title": title.get_text(strip=True),
                            "link":  link.get_text(strip=True) if link else "",
                            "date":  date.get_text(strip=True)[:22] if date else "",
                        })
                if articles:
                    break          # use first successful feed
            except Exception:
                continue
        return articles


# ─────────────────────────────────────────────────────────────────────────────
# REUSABLE WIDGETS
# ─────────────────────────────────────────────────────────────────────────────
class LoadingSpinner(ctk.CTkLabel):
    """Animated loading label (cycles through · chars)."""

    FRAMES = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]

    def __init__(self, master, **kwargs):
        super().__init__(master, text=self.FRAMES[0], font=("Consolas", 24),
                         text_color=F1_ACCENT, **kwargs)
        self._idx = 0
        self._job = None

    def start(self):
        self._tick()

    def _tick(self):
        self._idx = (self._idx + 1) % len(self.FRAMES)
        self.configure(text=self.FRAMES[self._idx])
        self._job = self.after(80, self._tick)

    def stop(self):
        if self._job:
            self.after_cancel(self._job)
            self._job = None


class SectionHeader(ctk.CTkFrame):
    """Red-accented section header banner."""

    def __init__(self, master, title: str, subtitle: str = "", **kwargs):
        super().__init__(master, fg_color=F1_PANEL, corner_radius=0, **kwargs)

        accent = ctk.CTkFrame(self, width=5, fg_color=F1_RED, corner_radius=0)
        accent.pack(side="left", fill="y", padx=(0, 14))

        txt_frame = ctk.CTkFrame(self, fg_color="transparent")
        txt_frame.pack(side="left", fill="both", expand=True)

        ctk.CTkLabel(txt_frame, text=title,
                     font=ctk.CTkFont("Arial", 20, weight="bold"),
                     text_color=F1_TEXT).pack(anchor="w")
        if subtitle:
            ctk.CTkLabel(txt_frame, text=subtitle,
                         font=ctk.CTkFont("Arial", 11),
                         text_color=F1_MUTED).pack(anchor="w")


class TeamBadge(ctk.CTkFrame):
    """Small coloured pill showing a team name."""

    def __init__(self, master, team_name: str, **kwargs):
        color = TEAM_COLORS.get(team_name, "#555566")
        super().__init__(master, fg_color=color, corner_radius=6,
                         width=12, height=12, **kwargs)
        ctk.CTkLabel(self, text=team_name,
                     font=ctk.CTkFont("Arial", 10, weight="bold"),
                     text_color="white").pack(padx=8, pady=2)


# ─────────────────────────────────────────────────────────────────────────────
# TAB 1 — CONSTRUCTOR STANDINGS
# ─────────────────────────────────────────────────────────────────────────────
class ConstructorsTab(ctk.CTkFrame):

    def __init__(self, master, client: F1DataClient, **kwargs):
        super().__init__(master, fg_color=F1_DARK, **kwargs)
        self.client = client
        self._build_skeleton()
        self._load_async()

    def _build_skeleton(self):
        SectionHeader(
            self, "CONSTRUCTOR STANDINGS",
            subtitle="2026 Season · Jolpica API"
        ).pack(fill="x", padx=20, pady=(20, 0))

        # Main container: chart on left, table on right
        self.main = ctk.CTkFrame(self, fg_color="transparent")
        self.main.pack(fill="both", expand=True, padx=20, pady=10)
        self.main.columnconfigure(0, weight=3)
        self.main.columnconfigure(1, weight=2)
        self.main.rowconfigure(0, weight=1)

        # Chart placeholder
        self.chart_frame = ctk.CTkFrame(self.main, fg_color=F1_CARD, corner_radius=12)
        self.chart_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        # Table placeholder
        self.table_frame = ctk.CTkScrollableFrame(
            self.main, fg_color=F1_CARD, corner_radius=12,
            scrollbar_button_color=F1_ACCENT)
        self.table_frame.grid(row=0, column=1, sticky="nsew")

        # Spinner
        self.spinner = LoadingSpinner(self.chart_frame)
        self.spinner.pack(expand=True)
        self.spinner.start()

    def _load_async(self):
        threading.Thread(target=self._fetch, daemon=True).start()

    def _fetch(self):
        try:
            standings = self.client.constructor_standings()
            self.after(0, self._render, standings)
        except Exception as e:
            self.after(0, self._show_error, str(e))

    def _render(self, standings: list[dict]):
        self.spinner.stop()
        for w in self.chart_frame.winfo_children():
            w.destroy()
        for w in self.table_frame.winfo_children():
            w.destroy()

        # ── Bar Chart ──────────────────────────────────────────────────────
        top5 = standings[:5]
        names  = [s["Constructor"]["name"] for s in top5]
        points = [float(s["points"]) for s in top5]
        colors = [TEAM_COLORS.get(n, "#555566") for n in names]

        fig = Figure(figsize=(5, 4), dpi=95, facecolor=F1_CARD)
        ax  = fig.add_subplot(111, facecolor="#1A1A2E")
        bars = ax.bar(range(len(names)), points, color=colors,
                      width=0.55, zorder=3, edgecolor="none")

        # value labels on bars
        for bar, pts in zip(bars, points):
            ax.text(bar.get_x() + bar.get_width() / 2,
                    bar.get_height() + 1, f"{int(pts)}",
                    ha="center", va="bottom", color=F1_TEXT,
                    fontsize=9, fontweight="bold")

        ax.set_xticks(range(len(names)))
        ax.set_xticklabels(names, color=F1_TEXT, fontsize=9)
        ax.set_ylabel("Points", color=F1_MUTED, fontsize=9)
        ax.tick_params(colors=F1_MUTED, labelsize=8)
        ax.spines[["top", "right", "left", "bottom"]].set_visible(False)
        ax.yaxis.grid(True, color="#2A2A3E", linestyle="--", linewidth=0.7, zorder=0)
        ax.set_axisbelow(True)
        ax.set_title("Top 5 Constructors · Points", color=F1_TEXT,
                     fontsize=11, fontweight="bold", pad=12)
        fig.tight_layout(pad=1.5)

        canvas = FigureCanvasTkAgg(fig, master=self.chart_frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)

        # ── Table ──────────────────────────────────────────────────────────
        # Header row
        hdr = ctk.CTkFrame(self.table_frame, fg_color="#252535", corner_radius=8)
        hdr.pack(fill="x", padx=6, pady=(6, 2))
        for col, txt, w in [("Pos", "#", 4), ("Constructor", "CONSTRUCTOR", 20), ("Pts", "PTS", 6), ("Wins", "W", 4)]:
            ctk.CTkLabel(hdr, text=txt, width=w * 8,
                         font=ctk.CTkFont("Arial", 10, weight="bold"),
                         text_color=F1_ACCENT).pack(side="left", padx=8, pady=6)

        for i, s in enumerate(standings):
            row_bg = F1_CARD if i % 2 == 0 else "#1A1A28"
            row = ctk.CTkFrame(self.table_frame, fg_color=row_bg, corner_radius=6)
            row.pack(fill="x", padx=6, pady=1)

            pos  = s["position"]
            name = s["Constructor"]["name"]
            pts  = s["points"]
            wins = s["wins"]

            ctk.CTkLabel(row, text=pos, width=30,
                         font=ctk.CTkFont("Consolas", 11, weight="bold"),
                         text_color=F1_RED).pack(side="left", padx=8, pady=6)

            dot = ctk.CTkFrame(row, width=10, height=10, corner_radius=5,
                               fg_color=TEAM_COLORS.get(name, "#555566"))
            dot.pack(side="left", padx=(0, 4))
            ctk.CTkLabel(row, text=name, width=140,
                         font=ctk.CTkFont("Arial", 11, weight="bold"),
                         text_color=F1_TEXT, anchor="w").pack(side="left")

            ctk.CTkLabel(row, text=pts, width=40,
                         font=ctk.CTkFont("Consolas", 11),
                         text_color=F1_TEXT).pack(side="left", padx=4)
            ctk.CTkLabel(row, text=wins, width=30,
                         font=ctk.CTkFont("Consolas", 11),
                         text_color=F1_MUTED).pack(side="left", padx=4)

    def _show_error(self, msg: str):
        self.spinner.stop()
        ctk.CTkLabel(self.chart_frame, text=f"⚠  {msg}",
                     text_color=F1_RED, wraplength=300).pack(expand=True)


# ─────────────────────────────────────────────────────────────────────────────
# TAB 2 — DRIVER STANDINGS
# ─────────────────────────────────────────────────────────────────────────────
class DriversTab(ctk.CTkFrame):

    def __init__(self, master, client: F1DataClient, **kwargs):
        super().__init__(master, fg_color=F1_DARK, **kwargs)
        self.client = client
        self._build_skeleton()
        self._load_async()

    def _build_skeleton(self):
        SectionHeader(
            self, "DRIVER STANDINGS",
            subtitle="2026 Season · Jolpica API"
        ).pack(fill="x", padx=20, pady=(20, 0))

        self.scroll = ctk.CTkScrollableFrame(
            self, fg_color="transparent",
            scrollbar_button_color=F1_ACCENT)
        self.scroll.pack(fill="both", expand=True, padx=20, pady=10)

        self.spinner = LoadingSpinner(self.scroll)
        self.spinner.pack(pady=60)
        self.spinner.start()

    def _load_async(self):
        threading.Thread(target=self._fetch, daemon=True).start()

    def _fetch(self):
        try:
            standings = self.client.driver_standings()
            self.after(0, self._render, standings)
        except Exception as e:
            self.after(0, self._show_error, str(e))

    def _render(self, standings: list[dict]):
        self.spinner.stop()
        for w in self.scroll.winfo_children():
            w.destroy()

        # Column headers
        hdr = ctk.CTkFrame(self.scroll, fg_color="#252535", corner_radius=8)
        hdr.pack(fill="x", pady=(0, 4))
        for txt, pad in [("POS", 12), ("DRIVER", 0), ("TEAM", 0), ("PTS", 0), ("WINS", 12)]:
            ctk.CTkLabel(hdr, text=txt,
                         font=ctk.CTkFont("Arial", 10, weight="bold"),
                         text_color=F1_ACCENT).pack(side="left", padx=pad, pady=8)

        for i, s in enumerate(standings):
            drv  = s["Driver"]
            con  = s["Constructors"][0]["name"]
            name = f"{drv['givenName']} {drv['familyName']}"
            num  = drv.get("permanentNumber", "—")
            pos  = s["position"]
            pts  = s["points"]
            wins = s["wins"]

            row_bg = F1_CARD if i % 2 == 0 else "#1A1A28"
            row = ctk.CTkFrame(self.scroll, fg_color=row_bg, corner_radius=8)
            row.pack(fill="x", pady=2)

            # Position badge
            badge_color = (F1_RED if pos == "1" else
                           "#C0C0C0" if pos == "2" else
                           "#CD7F32" if pos == "3" else "#2A2A3A")
            pos_badge = ctk.CTkFrame(row, fg_color=badge_color, corner_radius=6, width=36)
            pos_badge.pack(side="left", padx=10, pady=6)
            ctk.CTkLabel(pos_badge, text=pos, width=36,
                         font=ctk.CTkFont("Consolas", 12, weight="bold"),
                         text_color="white").pack(pady=2)

            # Number
            ctk.CTkLabel(row, text=f"#{num}", width=36,
                         font=ctk.CTkFont("Consolas", 10),
                         text_color=F1_MUTED).pack(side="left", padx=(0, 8))

            # Name
            ctk.CTkLabel(row, text=name, width=180, anchor="w",
                         font=ctk.CTkFont("Arial", 12, weight="bold"),
                         text_color=F1_TEXT).pack(side="left")

            # Team badge
            TeamBadge(row, con).pack(side="left", padx=10)

            # Points
            ctk.CTkLabel(row, text=pts, width=50,
                         font=ctk.CTkFont("Consolas", 12),
                         text_color=F1_TEXT).pack(side="left", padx=4)

            # Wins
            ctk.CTkLabel(row, text=f"🏆 {wins}", width=48,
                         font=ctk.CTkFont("Arial", 11),
                         text_color="#FFD700").pack(side="left")

    def _show_error(self, msg: str):
        self.spinner.stop()
        ctk.CTkLabel(self.scroll, text=f"⚠  {msg}",
                     text_color=F1_RED, wraplength=400).pack(pady=40)


# ─────────────────────────────────────────────────────────────────────────────
# TAB 3 — TEAM ROSTER
# ─────────────────────────────────────────────────────────────────────────────
class RosterTab(ctk.CTkFrame):

    def __init__(self, master, client: F1DataClient, **kwargs):
        super().__init__(master, fg_color=F1_DARK, **kwargs)
        self.client = client
        self._build_skeleton()
        self._load_async()

    def _build_skeleton(self):
        SectionHeader(
            self, "TEAM ROSTER",
            subtitle="2026 Driver Line-ups · Jolpica API"
        ).pack(fill="x", padx=20, pady=(20, 0))

        self.scroll = ctk.CTkScrollableFrame(
            self, fg_color="transparent",
            scrollbar_button_color=F1_ACCENT)
        self.scroll.pack(fill="both", expand=True, padx=20, pady=10)

        self.spinner = LoadingSpinner(self.scroll)
        self.spinner.pack(pady=60)
        self.spinner.start()

    def _load_async(self):
        threading.Thread(target=self._fetch, daemon=True).start()

    def _fetch(self):
        try:
            roster = self.client.roster()
            self.after(0, self._render, roster)
        except Exception as e:
            self.after(0, self._show_error, str(e))

    def _render(self, roster: dict[str, list[str]]):
        self.spinner.stop()
        for w in self.scroll.winfo_children():
            w.destroy()

        # 2-column grid
        self.scroll.columnconfigure(0, weight=1)
        self.scroll.columnconfigure(1, weight=1)

        for idx, (team, drivers) in enumerate(roster.items()):
            color = TEAM_COLORS.get(team, "#555566")
            card = ctk.CTkFrame(self.scroll, fg_color=F1_CARD, corner_radius=14,
                                border_width=2, border_color=color)
            row, col = divmod(idx, 2)
            card.grid(row=row, column=col, padx=10, pady=10, sticky="nsew")

            # Team colour stripe
            stripe = ctk.CTkFrame(card, fg_color=color, corner_radius=10, height=5)
            stripe.pack(fill="x")

            ctk.CTkLabel(card, text=team,
                         font=ctk.CTkFont("Arial", 15, weight="bold"),
                         text_color=color).pack(anchor="w", padx=16, pady=(12, 4))

            ctk.CTkFrame(card, fg_color="#333344", height=1).pack(fill="x", padx=16)

            for driver in drivers:
                row_f = ctk.CTkFrame(card, fg_color="transparent")
                row_f.pack(fill="x", padx=16, pady=4)
                dot = ctk.CTkFrame(row_f, width=8, height=8, corner_radius=4,
                                   fg_color=color)
                dot.pack(side="left", padx=(0, 8))
                ctk.CTkLabel(row_f, text=driver,
                             font=ctk.CTkFont("Arial", 13),
                             text_color=F1_TEXT).pack(side="left")

            ctk.CTkFrame(card, height=10, fg_color="transparent").pack()

    def _show_error(self, msg: str):
        self.spinner.stop()
        ctk.CTkLabel(self.scroll, text=f"⚠  {msg}",
                     text_color=F1_RED, wraplength=400).pack(pady=40)


# ─────────────────────────────────────────────────────────────────────────────
# TAB 4 — LIVE NEWS
# ─────────────────────────────────────────────────────────────────────────────
class NewsTab(ctk.CTkFrame):

    def __init__(self, master, scraper: NewsScraper, **kwargs):
        super().__init__(master, fg_color=F1_DARK, **kwargs)
        self.scraper = scraper
        self._build_skeleton()
        self._load_async()

    def _build_skeleton(self):
        top = ctk.CTkFrame(self, fg_color=F1_PANEL, corner_radius=0)
        top.pack(fill="x", padx=0, pady=0)

        SectionHeader(
            top, "LIVE F1 NEWS",
            subtitle="Latest headlines · motorsport.com / autosport.com"
        ).pack(fill="x", padx=20, pady=20)

        self.refresh_btn = ctk.CTkButton(
            top, text="⟳  Refresh", width=110, height=32,
            fg_color=F1_RED, hover_color="#C0001D", corner_radius=8,
            font=ctk.CTkFont("Arial", 12, weight="bold"),
            command=self._refresh)
        self.refresh_btn.pack(side="right", padx=20, pady=20)

        self.scroll = ctk.CTkScrollableFrame(
            self, fg_color="transparent",
            scrollbar_button_color=F1_ACCENT)
        self.scroll.pack(fill="both", expand=True, padx=20, pady=10)

        self.spinner = LoadingSpinner(self.scroll)
        self.spinner.pack(pady=60)
        self.spinner.start()

    def _refresh(self):
        for w in self.scroll.winfo_children():
            w.destroy()
        self.spinner = LoadingSpinner(self.scroll)
        self.spinner.pack(pady=60)
        self.spinner.start()
        self._load_async()

    def _load_async(self):
        threading.Thread(target=self._fetch, daemon=True).start()

    def _fetch(self):
        try:
            articles = self.scraper.fetch()
            self.after(0, self._render, articles)
        except Exception as e:
            self.after(0, self._show_error, str(e))

    def _render(self, articles: list[dict]):
        self.spinner.stop()
        for w in self.scroll.winfo_children():
            w.destroy()

        if not articles:
            ctk.CTkLabel(self.scroll,
                         text="No news articles found. Check your internet connection.",
                         text_color=F1_MUTED, wraplength=500).pack(pady=60)
            return

        for i, article in enumerate(articles):
            card = ctk.CTkFrame(self.scroll, fg_color=F1_CARD, corner_radius=12,
                                border_width=1, border_color="#2A2A3A")
            card.pack(fill="x", pady=5)
            card.bind("<Enter>", lambda e, c=card: c.configure(border_color=F1_ACCENT))
            card.bind("<Leave>", lambda e, c=card: c.configure(border_color="#2A2A3A"))

            inner = ctk.CTkFrame(card, fg_color="transparent")
            inner.pack(fill="x", padx=16, pady=12)

            # Headline number + title
            num_lbl = ctk.CTkLabel(inner, text=f"{i+1:02d}",
                                   font=ctk.CTkFont("Consolas", 20, weight="bold"),
                                   text_color=F1_RED, width=40)
            num_lbl.pack(side="left", padx=(0, 12))

            txt_col = ctk.CTkFrame(inner, fg_color="transparent")
            txt_col.pack(side="left", fill="both", expand=True)

            title_lbl = ctk.CTkLabel(
                txt_col, text=article["title"],
                font=ctk.CTkFont("Arial", 12, weight="bold"),
                text_color=F1_TEXT, wraplength=700, anchor="w", justify="left")
            title_lbl.pack(anchor="w")

            if article.get("date"):
                ctk.CTkLabel(txt_col, text=article["date"],
                             font=ctk.CTkFont("Arial", 10),
                             text_color=F1_MUTED).pack(anchor="w", pady=(2, 0))

            # Open-in-browser button
            if article.get("link"):
                link = article["link"]
                btn = ctk.CTkButton(
                    inner, text="→", width=32, height=32,
                    fg_color="#252535", hover_color=F1_ACCENT,
                    corner_radius=8, font=ctk.CTkFont("Arial", 14),
                    command=lambda u=link: webbrowser.open(u))
                btn.pack(side="right", padx=(12, 0))

    def _show_error(self, msg: str):
        self.spinner.stop()
        ctk.CTkLabel(self.scroll, text=f"⚠  Failed to load news: {msg}",
                     text_color=F1_RED, wraplength=500).pack(pady=60)


# ─────────────────────────────────────────────────────────────────────────────
# MAIN APPLICATION
# ─────────────────────────────────────────────────────────────────────────────
class F1DashboardApp(ctk.CTk):

    def __init__(self):
        super().__init__()
        self.title("2026 F1 Dashboard")
        self.geometry("1280x780")
        self.minsize(1000, 650)
        self.configure(fg_color=F1_DARK)

        # Services
        self._client  = F1DataClient()
        self._scraper = NewsScraper()

        self._build_titlebar()
        self._build_tabs()

    # ── Title Bar ─────────────────────────────────────────────────────────
    def _build_titlebar(self):
        bar = ctk.CTkFrame(self, fg_color=F1_PANEL, corner_radius=0, height=56)
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)

        # F1 "logo"
        logo = ctk.CTkLabel(
            bar,
            text="  F1",
            font=ctk.CTkFont("Arial", 26, weight="bold"),
            text_color=F1_RED)
        logo.pack(side="left", padx=(20, 0))

        ctk.CTkLabel(
            bar,
            text="  DASHBOARD  ·  2026",
            font=ctk.CTkFont("Arial", 13),
            text_color=F1_MUTED).pack(side="left", padx=(0, 20), pady=16)

        # Season info pill
        pill = ctk.CTkFrame(bar, fg_color="#252535", corner_radius=20)
        pill.pack(side="right", padx=20, pady=10)
        ctk.CTkLabel(pill, text="🏁  Season In Progress",
                     font=ctk.CTkFont("Arial", 11),
                     text_color=F1_ACCENT).pack(padx=14, pady=4)

    # ── Tab View ──────────────────────────────────────────────────────────
    def _build_tabs(self):
        self.tabs = ctk.CTkTabview(
            self,
            fg_color=F1_DARK,
            segmented_button_fg_color=F1_PANEL,
            segmented_button_selected_color=F1_RED,
            segmented_button_selected_hover_color="#C0001D",
            segmented_button_unselected_color=F1_PANEL,
            segmented_button_unselected_hover_color="#2A2A3A",
            text_color=F1_TEXT,
            text_color_disabled=F1_MUTED,
        )
        self.tabs.pack(fill="both", expand=True, padx=10, pady=(4, 10))

        tab_names = [
            "🏗  Constructors",
            "🪖  Drivers",
            "👥  Team Roster",
            "📰  Live News",
        ]
        for name in tab_names:
            self.tabs.add(name)

        ConstructorsTab(self.tabs.tab("🏗  Constructors"), self._client).pack(fill="both", expand=True)
        DriversTab(self.tabs.tab("🪖  Drivers"),       self._client).pack(fill="both", expand=True)
        RosterTab(self.tabs.tab("👥  Team Roster"),    self._client).pack(fill="both", expand=True)
        NewsTab(self.tabs.tab("📰  Live News"),        self._scraper).pack(fill="both", expand=True)


# ─────────────────────────────────────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app = F1DashboardApp()
    app.mainloop()
