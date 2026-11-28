"""Build the final-year IACA-X report from the delivered measured artifacts."""
import argparse
import json
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/"output/pdf/IACA-X_Final_Engineering_Report.pdf"
W, H = A4
MARGIN = 46
WIDTH = W-2*MARGIN
INK = HexColor("#142436")
MUTED = HexColor("#42576a")
ACCENT = HexColor("#126a88")
PALE = HexColor("#eaf2f6")
GRID = HexColor("#ccd9df")
NAMES = {"dependency":"Dependency PSIS", "psis":"PSIS", "edf":"EDF", "fifo":"FIFO"}
PAL = [HexColor(c) for c in ("#086788", "#6949a1", "#9d5916", "#546373")]
CASES = {"cpu_only":"CPU-only", "wire_only":"Bandwidth-only", "mixed":"Mixed",
         "flash":"Flash", "unstructured_shift":"Unstructured burst", "steady":"Steady"}


def load(path):
    return json.loads((ROOT/path).read_text(encoding="utf-8"))


def pct(value):
    return f"{100*value:.1f}%"


def points(value):
    return f"{100*value:+.2f} pp"


class Report:
    def __init__(self, path):
        self.canvas = canvas.Canvas(str(path), pagesize=A4, invariant=True)
        self.canvas.setTitle("IACA-X Final-Year Engineering Project Report")
        self.canvas.setAuthor("IACA-X project")
        self.page = 0

    def start(self, subject):
        self.page += 1
        c = self.canvas
        c.setFillColor(INK)
        c.rect(0, H-29, W, 29, fill=1, stroke=0)
        c.setFillColor(white)
        c.setFont("Helvetica-Bold", 9)
        c.drawString(MARGIN, H-19, "IACA-X  /  ENGINEERING PROJECT")
        c.setFont("Helvetica", 8)
        c.drawRightString(W-MARGIN, H-19, "20 NOVEMBER 2026")
        c.setFillColor(MUTED)
        c.drawString(MARGIN, 30, subject)
        c.drawRightString(W-MARGIN, 30, f"{self.page:02d}")
        c.setStrokeColor(GRID)
        c.line(MARGIN, 42, W-MARGIN, 42)
        self.y = H-63

    def paragraph(self, text, size=10.5, leading=15.5, color=INK, font="Helvetica",
                  x=MARGIN, width=WIDTH, space=9):
        style = ParagraphStyle("block", fontName=font, fontSize=size, leading=leading,
                               textColor=color, splitLongWords=False)
        p = Paragraph(escape(text), style)
        _, height = p.wrap(width, 999)
        if self.y-height < 48:
            raise ValueError(f"Page {self.page} overflow at {text[:60]}")
        p.drawOn(self.canvas, x, self.y-height)
        self.y -= height+space

    def title(self, text):
        self.paragraph(text, 28, 32, font="Helvetica-Bold", space=16)

    def sub(self, text):
        self.y -= 5
        self.paragraph(text, 14, 17, ACCENT, "Helvetica-Bold", space=5)

    def code(self, lines):
        c = self.canvas
        height = len(lines)*15+14
        if self.y-height < 48:
            raise ValueError("Code overflow")
        c.setFillColor(PALE)
        c.roundRect(MARGIN, self.y-height, WIDTH, height, 5, fill=1, stroke=0)
        c.setFillColor(INK)
        c.setFont("Courier", 8)
        for i, line in enumerate(lines):
            if c.stringWidth(line, "Courier", 8) > WIDTH-20:
                raise ValueError("Code line too wide")
            c.drawString(MARGIN+10, self.y-16-i*15, line)
        self.y -= height+12

    def table(self, columns, values, widths, step=23):
        c = self.canvas
        if self.y-step*(len(values)+1) < 48:
            raise ValueError("Table overflow")
        for i, row in enumerate([columns, *values]):
            c.setFillColor(INK if i == 0 else (PALE if i % 2 else white))
            c.rect(MARGIN, self.y-step, WIDTH, step, fill=1, stroke=0)
            c.setFillColor(white if i == 0 else INK)
            c.setFont("Helvetica-Bold" if i == 0 else "Helvetica", 8.6)
            x = MARGIN
            for value, width in zip(row, widths):
                value = str(value)
                font = "Helvetica-Bold" if i == 0 else "Helvetica"
                if c.stringWidth(value, font, 8.6) > width-7:
                    raise ValueError(f"Cell too wide: {value}")
                c.drawString(x+5, self.y-step+7, value)
                x += width
            self.y -= step
        self.y -= 12

    def flow(self):
        c = self.canvas
        labels = ["HTTP offer", "Admit pair", "Reserve", "Confirm", "Response"]
        notes = ["fixed schedule", "bounded queue", "SQLite commit", "SQLite commit", "receipt"]
        gap, box = 14, (WIDTH-56)/5
        bottom = self.y-51
        for i, (label, note) in enumerate(zip(labels, notes)):
            x = MARGIN+i*(box+gap)
            c.setFillColor(PALE)
            c.roundRect(x, bottom, box, 48, 5, fill=1, stroke=0)
            c.setFillColor(INK)
            c.setFont("Helvetica-Bold", 9)
            c.drawCentredString(x+box/2, bottom+27, label)
            c.setFillColor(MUTED)
            c.setFont("Helvetica", 7.5)
            c.drawCentredString(x+box/2, bottom+13, note)
            if i < len(labels)-1:
                c.setStrokeColor(ACCENT)
                c.line(x+box+2, bottom+24, x+box+12, bottom+24)
                c.line(x+box+12, bottom+24, x+box+8, bottom+27)
                c.line(x+box+12, bottom+24, x+box+8, bottom+21)
        self.y = bottom-14

    def chart(self, rates):
        c = self.canvas
        x, y = MARGIN+37, self.y-153
        width, height = WIDTH-54, 137
        xs = [int(rate) for rate in rates]
        for mark in range(0, 101, 25):
            yy = y+height*mark/100
            c.setStrokeColor(GRID)
            c.line(x, yy, x+width, yy)
            c.setFont("Helvetica", 8)
            c.setFillColor(MUTED)
            c.drawRightString(x-6, yy-3, str(mark))
        for load in xs:
            xx = x+(load-min(xs))/(max(xs)-min(xs))*width
            c.drawCentredString(xx, y-13, str(load))
        c.drawCentredString(x+width/2, y-28, "Offered HTTP requests per second")
        c.drawString(MARGIN, y+height+8, "Critical on time (%)")
        for index, (policy, name) in enumerate(NAMES.items()):
            color = PAL[index]
            coords = [(x+(load-min(xs))/(max(xs)-min(xs))*width,
                       y+height*rates[str(load)][policy]["critical_ontime"]) for load in xs]
            c.setStrokeColor(color)
            c.setLineWidth(1.35)
            for (x1,y1), (x2,y2) in zip(coords, coords[1:]):
                c.line(x1,y1,x2,y2)
            c.setFillColor(color)
            for xx, yy in coords:
                c.circle(xx, yy, 2.6, fill=1, stroke=0)
            c.rect(MARGIN+index*117, y-47, 7, 7, fill=1, stroke=0)
            c.drawString(MARGIN+index*117+11, y-46, name)
        c.setLineWidth(1)
        self.y = y-62

    def finish(self):
        self.canvas.showPage()


def build(path, live, sim, tick, controlled):
    report = Report(path)
    rates = live["rates"]
    load = max(rates, key=int)
    peak = rates[load]
    passing = {name: max((int(r) for r,v in rates.items() if v[name]["all_repeats_pass"]), default=0)
               for name in NAMES}
    dep = peak["dependency"]
    psis = peak["psis"]

    report.start("Abstract and project outcomes")
    report.paragraph("FINAL-YEAR ENGINEERING PROJECT REPORT", 10, 14, ACCENT, "Helvetica-Bold")
    report.title("IACA-X\nDependency-aware\ncommunication scheduling".replace("\n", " "))
    report.paragraph("An experimental scheduler, an ordered reservation service, and a research console", 16, 22, MUTED)
    report.y -= 24
    report.sub("Abstract")
    report.paragraph("IACA-X studies whether promoting a ready predecessor can improve deadline attainment without weakening message contracts. A virtual simulator isolates compute and link pressure. A separate localhost service exercises real HTTP, SQLite transactions, versioned reservation state and bounded dispatch with synthetic inventory.")
    report.sub("Measured outcomes")
    report.paragraph(f"The staged load sweep audited {live['audited_runs']} runs and {live['total_requests']:,} offered HTTP requests. At {load} requests/s, dependency scheduling reached {pct(dep['critical_ontime'])} critical on time versus {pct(psis['critical_ontime'])} for PSIS. The highest tested rate clearing both deadlines in every staged dependency repeat was {passing['dependency']} requests/s.")
    report.paragraph("The independent 300-run simulator study gained 2.11, 1.21 and 1.29 percentage points over PSIS in three ordered cases. It tied PSIS across three chain-free guardrails. Conditional critical p99 rose in the ordered cases. These results describe the measured local host and synthetic traces.")
    report.sub("Deliverables")
    report.paragraph("Executable benchmarks, frozen inputs with source hashes, per-request and aggregate CSV files, a localhost research console, staged API tests, and a step-by-step demo guide.")
    report.finish()

    report.start("Architecture and invariants")
    report.title("System architecture")
    report.sub("Staged localhost path")
    report.flow()
    report.paragraph("One validated checkout admits two explicit jobs under a 48-job cap. Confirmation stays ineligible until the reservation commits. A bounded HTTP worker pool feeds one dispatch lane. Background snapshot reads share that lane and compete for service.")
    report.sub("Persistent state and restart")
    report.paragraph("The reserve transaction inserts a unique key with its quantity and deducts stock atomically. Confirm performs a conditional reserved-to-confirmed update. A matching retry joins a pending operation or reuses the database row. A changed quantity returns HTTP 409. After interruption, the same key resumes a committed reservation and can confirm without deducting stock again. Pending reservations do not expire in this prototype.")
    report.sub("Policy isolation")
    report.paragraph("FIFO, EDF, PSIS and dependency-aware PSIS share admission, eligibility, operation costs and database behavior. The live dependency variant uses a cheap bounded promotion of a ready reservation whose confirmation deadline is close. Existing sandbox operations and state stay separate.")
    report.sub("Separate simulator and dashboard")
    report.paragraph("The discrete-event simulator has independent compute and wire budgets, ordered request versions, freshness contracts and an audit trail. The dashboard loads published synthetic benchmark metrics and the independent staged measurements, with each source labeled. It still supports the original sandbox and seeded simulation comparison.")
    report.finish()

    report.start("Experimental methodology")
    report.title("Method and pass criteria")
    report.sub("Matched open-loop workload")
    report.paragraph(f"Four fixed offered rates ({', '.join(rates)} requests/s), three repeats and four policies. Each run schedules requests for three seconds and drains them. The same schedule, duplicate pattern and background mix are used for every policy at a rate. Policy order rotates across repeats. Each run creates a fresh on-disk SQLite WAL store with FULL synchronization.")
    report.paragraph("Every fourth offer is a background stock read. A deterministic subset of checkout offers retries the previous key. Critical logical operations are counted by their original offer time and first successful response, including responses to same-key retries. Completion beyond the deadline does not enter the on-time numerator.")
    report.sub("Metrics and capacity convention")
    report.paragraph("Critical and background deadlines are 140 ms and 180 ms from scheduled offer to HTTP response. Client scheduling lag is included. Critical p95 covers completed logical operations. Stage waiting and service are separately timed inside the server. Confirmation waiting begins when the reservation commits; it does not include the dependency wait before readiness.")
    report.paragraph("The tested capacity criterion is at least 95% critical and 90% background on time in every repeat at a given offered rate. These short windows bound only the tested configuration. Paired simulator intervals resample ten seeds. Live bootstrap intervals from three repeats are descriptive.")
    report.sub("Development optimization")
    if tick:
        fixed = [float(r["critical_p95_ms"]) for r in tick if r["batching"] == "fixed-tick"]
        early = [float(r["critical_p95_ms"]) for r in tick if r["batching"] == "early-ready"]
        report.paragraph(f"On a separate development workload at 95 requests/s, checkout p95 was {min(fixed):.0f}-{max(fixed):.0f} ms with fixed-tick dispatch and {min(early):.0f}-{max(early):.0f} ms with early-ready dispatch across two repeats each. Early-ready mode keeps the two-stage dispatch cap and releases the batch when two eligible jobs are present. It was frozen for all final policies.")
    report.finish()

    report.start("Real localhost results")
    report.title("Staged localhost results")
    report.chart(rates)
    report.paragraph("Real loopback HTTP and durable local SQLite commits with synthetic inputs. Each point averages three repeat-level values.")
    report.sub(f"Highest offered load ({load} requests/s)")
    report.table(("Policy","C0 on time","Background","C0 p95","Reserve wait","Confirm wait"),
                 [(name,pct(peak[p]["critical_ontime"]),pct(peak[p]["background_ontime"]),
                   f"{peak[p]['critical_p95_ms']:.0f} ms", f"{peak[p]['reserve_wait_p95_ms']:.0f} ms",
                   f"{peak[p]['confirm_wait_p95_ms']:.0f} ms") for p,name in NAMES.items()],
                 [107, 66, 73, 70, 85, WIDTH-401])
    report.paragraph("Reserve and confirm waits are p95 among unique confirmed operations with stage timing. Client-side pacing lag is included in end-to-end results and is reported separately in the CSV.")
    report.sub("Highest rate passing every repeat")
    report.paragraph("  /  ".join(f"{NAMES[p]} {passing[p]} req/s" for p in NAMES))
    report.paragraph("A separate 20-second check at 550 requests/s per policy covered 44,000 total offers. All four met both deadlines for every offer. Dependency PSIS critical p95 was 7.09 ms versus 6.84 ms for PSIS.")
    report.paragraph("The stage queue, local client workers, disk latency, and Windows scheduling are part of this observed system. A larger run or production deployment may have a different saturation point.")
    report.finish()

    if controlled:
        report.start("Controlled live contention")
        report.title("When promotion actually fires")
        report.paragraph("A separate localhost experiment adds explicit service delays of 7 ms to reserve, 4 ms to confirm and 1 ms to background reads. Actual SQLite writes and replay checks still run. The controlled delays model application work and are part of the observed response time.")
        rows = []
        for rate, group in controlled["rates"].items():
            dep, base = group["dependency"], group["psis"]
            rows.append((rate, pct(dep["critical_ontime"]), pct(base["critical_ontime"]),
                         pct(dep["background_ontime"]), pct(base["background_ontime"]),
                         f"{dep['promotions']:.0f}"))
        report.table(("Load","Dep. critical","PSIS critical","Dep. background","PSIS background","Promotions"),
                     rows, [57, 82, 84, 96, 105, WIDTH-424])
        report.paragraph(f"The experiment audited {controlled['audited_runs']} runs and {controlled['total_requests']:,} offered requests. Promotions are mean decisions per run. Critical and background on-time percentages both count all respective offers.")
        rate = "115"
        dep, base = (controlled["rates"][rate][policy] for policy in ("dependency", "psis"))
        delta = dep["critical_ontime"]-base["critical_ontime"]
        lo, hi = dep["on_time_change_vs_psis_ci95"]
        report.sub("Policy effect at 115 requests/s")
        report.paragraph(f"Dependency promotion changed critical on-time completion by {points(delta)} versus PSIS (descriptive interval {points(lo)} to {points(hi)}). The corresponding p95 reservation waits were {dep['reserve_wait_p95_ms']:.0f} and {base['reserve_wait_p95_ms']:.0f} ms. Confirmation waits were {dep['confirm_wait_p95_ms']:.0f} and {base['confirm_wait_p95_ms']:.0f} ms.")
        report.paragraph("This injected-load experiment demonstrates active promotion and its service tradeoffs. Its rates and results describe a different workload from the unpadded sweep and remain separate from the simulator.")
        report.finish()

    report.start("Simulator evidence and prior work")
    report.title("What the evidence supports")
    report.sub("Dependency-aware PSIS versus canonical PSIS")
    rows = []
    for case,data in sim["comparisons"].items():
        vs = data["psis"]
        c0 = vs["on_time_fraction"]
        lo, hi = c0["ci95"]
        rows.append((CASES[case], points(c0["paired_delta"]), f"[{100*lo:.2f}, {100*hi:.2f}] pp",
                     points(vs["optional_completion"]["paired_delta"])))
    report.table(("Condition","Critical change","Paired 95% interval","Optional change"),
                 rows, [135, 110, 136, WIDTH-381])
    report.paragraph("The cheap predecessor variant also met the ordered simulator point targets with lower planning overhead. The scored variant's gains did not translate to lower conditional p99. Prior DSR regressed on wire and mixed loads when it suppressed routine deltas. The follow-up kept those deltas.")
    report.sub("Prior art and scope")
    report.paragraph("Chetto, Silly and Bouchentouf (1990) studied deadlines with precedence constraints. Sha, Rajkumar and Lehoczky (1990) formalized priority inheritance for shared-resource blocking. RFC 3229 specifies HTTP delta base identification. IACA-X's deliverable is a reproducible comparison of bounded predecessor promotion with unchanged message semantics. Worldwide novelty and deadline guarantees remain unestablished.")
    report.paragraph("Sources: doi.org/10.1007/BF00365326  |  doi.org/10.1109/12.57058  |  RFC 3229", 9, 13, MUTED)
    report.sub("Limitations and next improvements")
    report.paragraph("The experiment uses direct two-job chains, one host, a single SQLite writer and synthetic traffic. Add longer chains, varied contention and explicitly expiring reservations. Repeat with longer windows and separate load generator hardware before using capacity estimates operationally.")
    report.finish()

    report.start("Reproduction and demonstration")
    report.title("Run and demonstrate")
    report.paragraph("Use Python 3.11+ from the project root. Choose fresh output paths. The operating services and benchmarks use the standard library. Report generation uses ReportLab.")
    report.code(["python -m unittest discover -s tests",
                 "python -m demo.server --port 8767",
                 "python -m staged.server --policy dependency --port 8769",
                 "python -m staged.benchmark --out results/staged-replay",
                 "python -m experiments.dependency_trial --out results/dependency-replay",
                 "python -m scripts.build_final_pdf"])
    report.sub("Presentation sequence")
    report.paragraph("Open http://127.0.0.1:8767/#evidence and switch the live load chart between critical completion, background completion and latency. Inspect the per-stage waiting table. Then compare it with the separately labeled simulator results. The existing dark interface also runs fresh paired synthetic simulations.")
    report.paragraph("Send an HTTP staged checkout, repeat the same key and inspect stock. The first response carries reserve and confirm queue/service metrics. The replay must never deduct stock again. Use the exact PowerShell and Bash commands in docs/FINAL_DEMO.md.")
    report.sub("Evidence files")
    report.paragraph("results/staged-final/frozen_config.json, runs.csv, requests.csv and summary.json contain the staged protocol and measured outcomes. results/dependency-psis contains the held-out simulator data. docs/FINAL_PROJECT.md carries the expanded methodology and measured comparisons.")
    report.paragraph("The staged benchmark uses temporary stores and binds only to loopback. The project has no external deployment.")
    report.finish()
    report.canvas.save()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    live = load("results/staged-final/summary.json")
    sim = load("results/dependency-psis/summary.json")
    tick_path = ROOT/"results/staged-tick-screen.csv"
    if tick_path.exists():
        import csv
        with tick_path.open(newline="", encoding="utf-8") as source:
            tick = list(csv.DictReader(source))
    else:
        tick = []
    controlled_path = ROOT/"results/staged-controlled/summary.json"
    controlled = load("results/staged-controlled/summary.json") if controlled_path.exists() else None
    build(args.out, live, sim, tick, controlled)


if __name__ == "__main__":
    main()



