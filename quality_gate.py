"""Preflight for premium films. Editorial source classifications require human review."""
import hashlib, json, math
from pathlib import Path

CONFIG = json.loads((Path(__file__).parent / "config/ancient_wisdom_premium.json").read_text())
BODY_KINDS = {"moving", "interview", "animated_photo", "graphic", "reading", "synthetic"}

def sha256(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def validate(timeline):
    shots = timeline["shots"]
    if not shots:
        raise ValueError("Empty timeline")
    totals = dict(authentic=0.0, animated_photo=0.0, graphics=0.0, synthetic=0.0)
    total = 0.0
    last_reading_end = -1e9
    intros, fresh, experts, errors, warnings = [], set(), set(), [], []
    for shot in shots:
        duration = float(shot["duration"])
        source_in = float(shot.get("start", 0))
        if not math.isfinite(duration) or not math.isfinite(source_in) or duration <= 0 or source_in < 0:
            raise ValueError("Invalid shot time")
        if not shot.get("credit"):
            raise ValueError("Missing source credit")
        kind = shot["kind"]
        if kind not in BODY_KINDS | {"intro", "ending"}:
            raise ValueError("Unknown visual category: " + kind)
        if kind == "reading":
            if total - last_reading_end < 180 - .001:
                raise ValueError("Reading gap must be at least 180 seconds")
            last_reading_end = total + duration
        if kind == "intro":
            intros.append((total, duration))
            if not shot.get("native_audio") or source_in != 0:
                errors.append("Intro must preserve native audio and start at source frame zero")
            if not shot.get("file") or not timeline.get("approved_intro_sha256"):
                errors.append("Approved intro file and fingerprint required")
            elif sha256(shot["file"]) != timeline["approved_intro_sha256"]:
                errors.append("Intro does not match approved fingerprint")
        elif kind != "ending":
            if kind in ("moving", "interview"):
                if shot.get("authentic") is not True:
                    errors.append("Moving/interview classification must be explicitly authenticated")
                totals["authentic"] += duration
                if shot.get("fresh"):
                    if not shot.get("original_source_id"):
                        errors.append("Fresh clips require original source ID (not crop/part ID)")
                    else:
                        fresh.add(shot["original_source_id"])
                if kind == "interview":
                    if not shot.get("native_audio") or not shot.get("speaker_id"):
                        errors.append("Interview requires native audio and a verified speaker ID")
                    else:
                        experts.add(shot["speaker_id"])
            elif kind == "animated_photo":
                totals["animated_photo"] += duration
            elif kind == "synthetic":
                totals["synthetic"] += duration
                if not shot.get("synthetic_disclosure"):
                    errors.append("Synthetic reconstruction disclosure missing")
            else:
                totals["graphics"] += duration
            if not shot.get("source_url") or shot.get("rights_status") != "cleared":
                errors.append("Source/rights clearance missing: " + str(shot.get("source")))
        total += duration
    body = sum(totals.values())
    if len(intros) != 1:
        errors.append("Exactly one approved introduction required")
    elif not (15 <= intros[0][0] <= 30 and abs(intros[0][1] - 45) <= .034):
        errors.append("Hook must be 15–30 seconds; intro must be 45 seconds")
    if body <= 0:
        errors.append("No documentary body")
    proportions = {k: v/body if body else 0 for k,v in totals.items()}
    if not .70 <= proportions["authentic"] <= .80:
        errors.append("Authentic moving footage must be 70–80% of body running time")
    if len(fresh) < 10:
        errors.append(f"Only {len(fresh)} distinct fresh original footage sources")
    if len(experts) < 2 and not timeline.get("documented_expert_research_alternative"):
        errors.append("Two authentic professional sources or documented research alternative required")
    if not 27*60 <= total <= 32*60:
        warnings.append("Runtime outside 27–32 minute target; document editorial reason")
    result = dict(seconds=total, body_seconds=body, visual_seconds=totals,
                  visual_fractions=proportions, fresh_sources=len(fresh),
                  interview_sources=len(experts), warnings=warnings, errors=errors,
                  editorial_review_required=True, publishable=False)
    if errors:
        raise ValueError("; ".join(dict.fromkeys(errors)))
    return result

if __name__ == "__main__":
    import sys
    print(json.dumps(validate(json.loads(Path(sys.argv[1]).read_text())), indent=2))
