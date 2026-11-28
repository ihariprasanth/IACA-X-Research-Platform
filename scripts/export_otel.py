"""Export measured relative stage durations through the OpenTelemetry SDK to a local JSON file."""
import argparse
import csv
from pathlib import Path

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
from opentelemetry.sdk.resources import Resource


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace_id")
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    with Path("results/platform-verified/requests.csv").open(encoding="utf-8",newline="") as file:
        row=next((r for r in csv.DictReader(file) if r["trace_id"]==args.trace_id),None)
    stages=("reserve_wait_ms","reserve_service_ms","confirm_wait_ms","confirm_service_ms")
    if not row or not all(row[k] for k in stages):
        parser.error("choose a completed request with stage timings")
    # Trace corpus stores durations; the fixed epoch is an explicit export origin, not a measured timestamp.
    anchor=1_000_000_000
    spans=[(key,round(float(row[key])*1_000_000)) for key in stages]
    with args.out.open("x",encoding="utf-8") as out:
        provider=TracerProvider(resource=Resource.create({"service.name":"iacax-staged-replay"}))
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter(out=out)))
        tracer=provider.get_tracer("iacax.trace-export")
        root=tracer.start_span("staged.checkout",start_time=anchor,attributes={
            "iacax.receipt.trace_id":args.trace_id,"iacax.timestamps":"relative export; wall clock unavailable"})
        context=trace.set_span_in_context(root)
        current=anchor
        for stage,duration in spans:
            span=tracer.start_span(stage,context=context,start_time=current)
            current+=duration
            span.end(end_time=current)
        root.end(end_time=current)
        provider.shutdown()


if __name__=="__main__":
    main()

