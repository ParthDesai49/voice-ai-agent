"""Draw the flow diagram and the one-page integration design (needs Graphviz installed).

    python -m scripts.make_diagrams
"""
import subprocess

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.config import ROOT

DOCS = ROOT / "docs"
STYLE = ('graph [fontname="Helvetica", pad=0.2]; node [shape=box, style="rounded,filled", fillcolor="#eef5f1", '
         'color="#12372a", fontname="Helvetica", fontsize=11]; edge [fontname="Helvetica", fontsize=9, color="#4b5d54"];')

FLOW = """digraph { %s rankdir=TB; nodesep=0.35; ranksep=0.4;
 start [label="Booked visit or waiting-list offer\\n(skip if do-not-call)", shape=oval];
 subgraph cluster_1 { label="Calling agent"; style=dashed; menu [label="Play menu 1 / 2 / 3"]; key [label="Read key\\nsave every response", shape=diamond]; }
 subgraph cluster_2 { label="Detail agent"; style=dashed; ask [label="Ask problem, landmark, slot"]; understand [label="LLM structured output\\n+ safety rules", shape=diamond]; rag [label="RAG over FAQ\\nanswer, or note for a person"]; }
 subgraph cluster_3 { label="Decision agent"; style=dashed; decide [label="Rules: book / release / hand off\\nlog a one-line reason", shape=diamond]; }
 human [label="Human handoff\\ngraph pauses (interrupt)", fillcolor="#fff1d6"];
 book [label="Book slot (unique index)"]; free [label="Release slot"]; wait [label="Call next waiting customer"]; done [label="Schedule updated", shape=oval];
 start -> menu -> key;
 key -> menu [label="wrong key / no answer\\n(limited retries)"];
 key -> ask [label="1 or 3"];
 key -> decide [label="2, retries over,\\nurgent, do not call"];
 ask -> understand;
 understand -> ask [label="next detail, slot full,\\none clarification"];
 understand -> rag [label="question"]; rag -> ask;
 understand -> decide [label="complete, cancel,\\nurgent, still unclear"];
 decide -> book [label="details ok"]; decide -> free [label="cancelled"]; decide -> human [label="urgent / unclear / no answer"];
 free -> wait; wait -> menu [constraint=false]; book -> done; human -> done [label="book / release / keep"];
}""" % STYLE

INTEGRATION = """digraph { %s rankdir=LR; nodesep=0.35; ranksep=0.75;
 platform [label="Existing booking platform\\n(owns bookings)"];
 queue [label="Webhook receiver\\n+ call queue"];
 agent [label="Agent service\\nLangGraph + FastAPI"];
 phone [label="Telephony\\n(Twilio / Exotel)"];
 customer [label="Customer", shape=oval];
 human [label="Support dashboard", fillcolor="#fff1d6"];
 db [label="PostgreSQL\\nstate, bookings, outbox", shape=cylinder];
 mongo [label="MongoDB\\ntranscripts, logs", shape=cylinder];
 llm [label="LLM + FAQ index\\n(traced in LangSmith)"];
 platform -> queue [label="booking webhooks"]; queue -> agent;
 agent -> platform [label="REST: slots, updates"];
 agent -> phone [label="start call"]; phone -> agent [label="key / speech / status"];
 phone -> customer [dir=both];
 agent -> human [label="handoff"]; human -> agent [label="resolve"];
 agent -> db; agent -> mongo; agent -> llm;
}""" % STYLE


def render(source: str, name: str) -> str:
    path = DOCS / name
    subprocess.run(["dot", "-Tpng", "-Gdpi=200", "-o", str(path)], input=source, text=True, check=True)
    return str(path)


def one_page(diagram: str) -> None:
    styles = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=styles["BodyText"], fontSize=7.8, leading=9.4)
    head = ParagraphStyle("h", parent=styles["Heading3"], fontSize=10, spaceBefore=6, spaceAfter=3)
    width = A4[0] - 24 * mm

    def table(rows, widths):
        data = [[Paragraph(cell, body) for cell in row] for row in rows]
        result = Table(data, colWidths=[width * w for w in widths])
        result.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#b8c6bf")),
                                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e4efe9")),
                                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                    ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
        return result

    w, h = ImageReader(diagram).getSize()
    scale = min(width / w, 72 * mm / h)
    story = [
        Paragraph("Integration design: plugging the voice agent into a booking platform", styles["Heading2"]),
        Paragraph("Proposed production design. The platform stays the source of truth for bookings; the agent "
                  "reads tomorrow's visits, calls, and writes outcomes back.", body),
        Spacer(1, 3 * mm), Image(diagram, width=w * scale, height=h * scale),
        Paragraph("APIs and webhooks", head),
        table([["<b>Direction</b>", "<b>Endpoint or event</b>", "<b>Purpose</b>"],
               ["Agent to platform", "GET /bookings?date=&amp;status=unconfirmed", "Build the call list (scheduled job each evening)"],
               ["Agent to platform", "GET /availability?date=", "Free technician slots"],
               ["Agent to platform", "PATCH /bookings/{id} with Idempotency-Key and If-Match version", "Confirm, move or cancel; 409 means someone changed it first"],
               ["Platform to agent", "booking.created / updated / cancelled", "Add, refresh or drop a call job"],
               ["Telephony to agent", "call.status, dtmf, speech.transcribed", "Each event resumes the paused graph (thread_id = call id)"],
               ["Agent to platform", "visit.confirmed / rescheduled / cancelled, handoff.created", "Notify dispatch and support"]],
              [0.17, 0.45, 0.38]),
        Paragraph("Database tables", head),
        table([["<b>Table</b>", "<b>Key columns</b>"],
               ["bookings (platform)", "id, customer_id, technician_id, date, slot, status, version; UNIQUE(technician_id, date, slot) where active"],
               ["call_jobs", "id, booking_id, thread_id, attempts, next_try_at, state"],
               ["call_responses, handoffs", "booking_id, input, outcome, time; reason, blocking, status, resolution"],
               ["webhook_events", "event_id UNIQUE, received_at, processed_at (drops duplicates)"],
               ["outbox", "id, event, payload, sent_at (written in the same transaction as the change)"],
               ["contact_preferences", "customer_id, do_not_call, opted_out_at, language"]], [0.24, 0.76]),
        Paragraph("Failure handling", head),
        table([["<b>Failure</b>", "<b>Response</b>"],
               ["No answer or busy", "Retry after a gap, 2 attempts, then a person; slot stays held, not dispatched"],
               ["Telephony provider down", "Job stays queued; exponential backoff; alert if calls are still pending at cut-off time"],
               ["LLM slow or wrong", "Timeout and 2 retries, then keyword rules; unclear goes to a person; safety words checked without the LLM"],
               ["Platform API down", "Outbox keeps the update and retries with the same Idempotency-Key"],
               ["Duplicate or late webhook", "event_id is unique; ignore events older than the booking version"],
               ["Slot taken meanwhile", "Database constraint or 409: offer another slot, else hand off"],
               ["Server restarts mid-call", "LangGraph checkpoint in PostgreSQL resumes the same thread"],
               ["Security and consent", "Verify webhook signatures; mask phone numbers in logs and traces; honour do-not-call; call only in allowed hours"]],
              [0.24, 0.76]),
    ]
    SimpleDocTemplate(str(DOCS / "integration_design.pdf"), pagesize=A4, leftMargin=12 * mm, rightMargin=12 * mm,
                      topMargin=8 * mm, bottomMargin=8 * mm).build(story)


if __name__ == "__main__":
    DOCS.mkdir(exist_ok=True)
    render(FLOW, "flow_diagram.png")
    one_page(render(INTEGRATION, "integration_architecture.png"))
