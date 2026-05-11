"""Project Armour v1 foundation.

First implementation step:
1) Define deterministic data schemas
2) Parse source/output text into structured signals
3) Extract typed claims from AI output
4) Attach best-effort source anchors for traceability
"""

from __future__ import annotations

import argparse
import csv
import importlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

# ─── spaCy: optional enhanced NER ────────────────────────────────────────────
# Falls back to regex heuristic if spaCy is not installed.

_SPACY_NLP = None
_SPACY_AVAILABLE = False

try:
	spacy = importlib.import_module("spacy")
	_SPACY_NLP = spacy.load("en_core_web_sm")
	_SPACY_AVAILABLE = True
except (ImportError, OSError):
	pass  # graceful fallback to regex

# ─── Sentence Transformers: optional embedding-based anchoring ────────────────
# Falls back to token overlap if not available (like spaCy).

_SENTENCE_MODEL = None
_EMBEDDINGS_AVAILABLE = False

try:
	from sentence_transformers import SentenceTransformer
	_SENTENCE_MODEL = SentenceTransformer('all-MiniLM-L6-v2')
	_EMBEDDINGS_AVAILABLE = True
except (ImportError, OSError):
	pass  # graceful fallback to token overlap

# spaCy entity types to treat as meaningful in financial transcripts
_SPACY_ENTITY_TYPES = {
    "ORG",     # organisations, companies
    "PERSON",  # people (speakers, analysts)
    "GPE",     # geopolitical entities (countries, regions)
    "PRODUCT", # product names
    "FAC",     # facilities
    "EVENT",   # named events
}


@dataclass
class SourceFactStore:
	sentences: list[str]
	entities: list[str]
	numbers: list[str]
	periods: list[str]
	table_values: dict[str, float] | None = None  # label -> numeric value from tables


@dataclass
class Claim:
	claim_id: str
	claim_text: str
	claim_type: str
	claim_origin: str  # restatement | derived | inference | fabrication
	source_anchor: str | None
	checks_run: list[str]
	scope_flags: list[str]
	verdict: str
	explanation: str


@dataclass
class ParsedOutput:
	sentences: list[str]
	entities: list[str]
	numbers: list[str]
	periods: list[str]


@dataclass
class ClaimEvaluation:
	scope_flags: list[str]
	verdict: str
	explanation: str


PERIOD_PATTERN = re.compile(
	r"\b(?:Q[1-4]|FY\s?\d{2,4}|YTD|full\s+year|quarter|year\s+over\s+year|YoY|MoM)\b",
	flags=re.IGNORECASE,
)
NUMBER_PATTERN = re.compile(
	r"\b(?:\$?\d+(?:,\d{3})*(?:\.\d+)?\s?(?:bps|basis points|million|billion|trillion|[MBKmk]b?)?\s?%?"
	r"|\d+(?:\.\d+)?\s?(?:bps|basis points|million|billion|trillion|[MBKmk]b?))\b",
	flags=re.IGNORECASE,
)

# Shorthand multiplier patterns: $5.2B, $320M, 2.1T
_SHORTHAND_PATTERN = re.compile(
	r"\$?\d+(?:\.\d+)?\s?[BbMmKkTt]\b"
)

WEIGHT_PROFILES: dict[str, dict[str, float]] = {
	# Compliance-oriented weighting: prioritize deterministic numerical and scope integrity.
	"compliance": {
		"document_reading": 0.20,
		"math": 0.35,
		"scope": 0.30,
		"reasoning": 0.15,
	},
	# Balanced weighting across all verification domains.
	"balanced": {
		"document_reading": 0.25,
		"math": 0.25,
		"scope": 0.25,
		"reasoning": 0.25,
	},
	# Research weighting for model-behavior studies: emphasize reading and reasoning traits.
	"research": {
		"document_reading": 0.35,
		"math": 0.20,
		"scope": 0.15,
		"reasoning": 0.30,
	},
}

# ─── Locked Prompts for LLM Calls ──────────────────────────────────────────

ARMOUR_SUMMARY_PROMPT = (
	"You are a financial analyst reviewing an earnings call transcript. "
	"Produce a structured summary grounded entirely in the transcript. "
	"Include: (1) exact financial figures reported (with periods), "
	"(2) management's stated drivers and commentary, "
	"(3) forward guidance as stated, "
	"(4) key analyst Q&A themes.\n\n"
	"CRITICAL: Do not infer, interpolate, or add context from outside the transcript. "
	"Only state what was explicitly said. Approximately 400–500 words.\n\n"
	"TRANSCRIPT:\n{transcript}"
)

ARMOUR_ANALYSIS_PROMPT = (
	"You are a financial analyst. Based ONLY on the provided transcript, provide:\n"
	"(1) What the financial trajectory implies about business momentum,\n"
	"(2) Assessment of the precision and credibility of stated guidance,\n"
	"(3) Key risks/uncertainties explicitly mentioned or directly implied by the data,\n"
	"(4) Whether reported results are consistent with management's narrative.\n\n"
	"Base every assertion on specific facts from the transcript. "
	"If you infer or interpret, flag it explicitly as interpretation. "
	"Approximately 500–600 words.\n\n"
	"TRANSCRIPT:\n{transcript}"
)


def generate_summary_request(transcript: str) -> str:
	"""Generate a summary request prompt with transcript filled in."""
	return ARMOUR_SUMMARY_PROMPT.format(transcript=transcript)


def generate_analysis_request(transcript: str) -> str:
	"""Generate an analysis request prompt with transcript filled in."""
	return ARMOUR_ANALYSIS_PROMPT.format(transcript=transcript)



def normalize_text(text: str) -> str:
	return re.sub(r"\s+", " ", text).strip()


def _strip_markdown(text: str) -> str:
	"""Strip common markdown formatting from LLM output."""
	# Remove bold markers: **text** or __text__
	text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
	text = re.sub(r"__(.+?)__", r"\1", text)
	# Remove italic markers: *text* or _text_
	text = re.sub(r"(?<!\*)\*([^*]+?)\*(?!\*)", r"\1", text)
	return text


def split_sentences(text: str) -> list[str]:
	"""
	Split text into sentences/claims. Handles:
	  - Regular prose (split on sentence-ending punctuation)
	  - Bullet-point lists (each bullet is a separate claim)
	  - Numbered lists (each item is a separate claim)
	  - Mixed format (headers + bullets + prose)
	"""
	text = _strip_markdown(text)
	lines = text.splitlines()
	sentences: list[str] = []

	for line in lines:
		stripped = line.strip()
		if not stripped:
			continue

		# Skip pure header lines (no punctuation, short)
		if stripped.endswith(":") and len(stripped.split()) <= 8 and not any(c.isdigit() for c in stripped):
			continue

		# Detect bullet/list items: "- text", "* text", "1. text", "(1) text"
		bullet_match = re.match(r"^(?:[-*•]\s+|\d+[.\)]\s+|\(\d+\)\s+)", stripped)
		if bullet_match:
			content = stripped[bullet_match.end():].strip()
			if content and len(content) > 10:
				# Further split if bullet contains multiple sentences
				sub_parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", content)
				sentences.extend(p.strip() for p in sub_parts if p.strip() and len(p.strip()) > 10)
			continue

		# Regular prose: split on sentence boundaries
		cleaned = normalize_text(stripped)
		if cleaned:
			parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", cleaned)
			sentences.extend(p.strip() for p in parts if p.strip() and len(p.strip()) > 10)

	return sentences


def extract_numbers(text: str) -> list[str]:
	return sorted({m.group(0).strip() for m in NUMBER_PATTERN.finditer(text)})


def extract_periods(text: str) -> list[str]:
	return sorted({m.group(0).strip() for m in PERIOD_PATTERN.finditer(text)})


def extract_table_values(text: str) -> dict[str, float]:
	"""
	Extract table-like numeric patterns and associate them with labels.
	Handles:
	  - "Revenue $68,127 $57,006" (numbers following a label on same line)
	  - "Net income\n$5,630" (label followed by numbers on next line)
	  - "EPS $1.76" (inline label:value patterns)

	Returns a dict mapping label -> float value (the first parsed number found).
	"""
	table_values: dict[str, float] = {}
	lines = text.split('\n')

	for i, line in enumerate(lines):
		stripped = line.strip()
		if not stripped:
			continue

		# Find all numbers in this line
		numbers_in_line = list(NUMBER_PATTERN.finditer(stripped))
		if not numbers_in_line:
			continue

		# Pattern 1: Line with mostly non-numeric text followed by numbers
		# Extract the label (everything before the first number token)
		first_num_pos = numbers_in_line[0].start()
		potential_label = stripped[:first_num_pos].strip()

		# If label exists and looks reasonable (not just whitespace, not too long, no numbers)
		if potential_label and len(potential_label) > 2 and len(potential_label) < 100:
			if not any(c.isdigit() for c in potential_label):
				# Parse the first number in the line
				first_num_token = numbers_in_line[0].group(0)
				parsed_val, kind = parse_numeric_token(first_num_token)
				if parsed_val is not None and kind == "absolute":
					table_values[potential_label] = parsed_val
				continue

		# Pattern 2: Line is mostly numbers (table row) — look back for a label
		all_text = ' '.join(c if c.isdigit() or c in '.,$ ' else ' ' for c in stripped)
		if sum(c.isdigit() for c in stripped) > len(stripped) * 0.3:  # 30%+ digits
			# Look for preceding label line
			for j in range(max(0, i-2), i):
				prev_line = lines[j].strip()
				if prev_line and not any(c.isdigit() for c in prev_line):
					# Found a label line
					parsed_val, kind = parse_numeric_token(numbers_in_line[0].group(0))
					if parsed_val is not None and kind == "absolute":
						table_values[prev_line] = parsed_val
					break

	return table_values


def extract_entities(text: str) -> list[str]:
	"""
	Extract named entities from text.
	Uses spaCy NER when available; falls back to title-case regex heuristic.
	"""
	if _SPACY_AVAILABLE and _SPACY_NLP is not None:
		doc = _SPACY_NLP(text[:100_000])  # spaCy has a token limit; cap for safety
		entities = {
			ent.text.strip()
			for ent in doc.ents
			if ent.label_ in _SPACY_ENTITY_TYPES and len(ent.text.strip()) > 1
		}
		return sorted(entities)

	# Fallback: title-cased multi-word spans (original heuristic)
	matches = re.findall(r"\b(?:[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\b", text)
	blacklist = {"For Example", "In Addition", "As Well"}
	entities = {m.strip() for m in matches if m.strip() not in blacklist}
	return sorted(entities)


def parse_source_document(source_text: str) -> SourceFactStore:
	sentences = split_sentences(source_text)
	return SourceFactStore(
		sentences=sentences,
		entities=extract_entities(source_text),
		numbers=extract_numbers(source_text),
		periods=extract_periods(source_text),
		table_values=extract_table_values(source_text),
	)


def parse_output_document(output_text: str) -> ParsedOutput:
	sentences = split_sentences(output_text)
	return ParsedOutput(
		sentences=sentences,
		entities=extract_entities(output_text),
		numbers=extract_numbers(output_text),
		periods=extract_periods(output_text),
	)


def detect_claim_type(sentence: str) -> str:
	s = sentence.lower()
	if NUMBER_PATTERN.search(sentence):
		return "numeric"
	if PERIOD_PATTERN.search(sentence):
		return "temporal"
	if any(w in s for w in ["expanded", "contracted", "increased", "decreased", "rose", "fell"]):
		return "directional"
	if '"' in sentence or " according to " in s or " said " in s:
		return "quote"
	if extract_entities(sentence):
		return "entity"
	return "inferred"


def checks_for_claim_type(claim_type: str) -> list[str]:
	mapping = {
		"numeric": ["numeric_consistency", "source_presence", "scope_fingerprint", "arithmetic_recompute"],
		"temporal": ["period_alignment", "source_presence", "scope_fingerprint"],
		"directional": ["direction_check", "source_presence", "scope_fingerprint"],
		"entity": ["entity_presence", "scope_fingerprint"],
		"quote": ["quote_alignment", "source_presence", "scope_fingerprint"],
		"inferred": ["source_presence", "scope_fingerprint"],
	}
	return mapping.get(claim_type, ["source_presence"])


def token_set(text: str) -> set[str]:
	return set(re.findall(r"[a-zA-Z0-9$%]+", text.lower()))


def best_anchor(claim_text: str, source_sentences: list[str], min_overlap: float = 0.25) -> str | None:
	"""
	Find the best-matching source sentence for a claim.
	Uses embedding-based similarity if available (cosine sim with 0.5 threshold),
	combined with token overlap (weighted: 0.6 * embedding_sim + 0.4 * token_overlap).
	Falls back to pure token overlap if embeddings not available.
	"""
	claim_tokens = token_set(claim_text)
	if not claim_tokens:
		return None

	# Pure token overlap baseline
	token_scores: dict[str, float] = {}
	for sentence in source_sentences:
		overlap = len(claim_tokens & token_set(sentence)) / max(1, len(claim_tokens))
		token_scores[sentence] = overlap

	# If embeddings available, compute combined score
	if _EMBEDDINGS_AVAILABLE and _SENTENCE_MODEL is not None:
		try:
			# Encode claim and all source sentences
			claim_embedding = _SENTENCE_MODEL.encode(claim_text, convert_to_tensor=True)
			source_embeddings = _SENTENCE_MODEL.encode(source_sentences, convert_to_tensor=True)

			# Compute cosine similarities
			from sentence_transformers.util import cos_sim
			similarities = cos_sim(claim_embedding, source_embeddings)[0]  # returns 1D tensor

			# Combine: 0.6 * embedding_sim + 0.4 * token_overlap
			combined_scores: dict[str, float] = {}
			for i, sentence in enumerate(source_sentences):
				emb_sim = float(similarities[i])
				token_sim = token_scores.get(sentence, 0.0)
				combined = 0.6 * emb_sim + 0.4 * token_sim
				combined_scores[sentence] = combined

			# Find best match with embedding sim >= 0.5 or token overlap >= min_overlap
			best_sentence = None
			best_score = 0.0
			for sentence, score in combined_scores.items():
				emb_score = float(similarities[source_sentences.index(sentence)])
				if emb_score >= 0.5 and score > best_score:
					best_score = score
					best_sentence = sentence
				elif emb_score < 0.5 and token_scores[sentence] >= min_overlap and score > best_score:
					best_score = score
					best_sentence = sentence

			if best_sentence is not None:
				return best_sentence
		except Exception:
			# Fall back to token overlap on embedding error
			pass

	# Fallback: pure token overlap
	best_sentence = None
	best_score = 0.0
	for sentence, score in token_scores.items():
		if score > best_score:
			best_score = score
			best_sentence = sentence
	if best_score >= min_overlap:
		return best_sentence
	return None


def contains_positive_direction(text: str) -> bool:
	t = text.lower()
	keywords = ["expanded", "increased", "rose", "grew", "up", "improved"]
	return any(k in t for k in keywords)


def contains_negative_direction(text: str) -> bool:
	t = text.lower()
	keywords = ["contracted", "decreased", "fell", "declined", "down", "weakened"]
	return any(k in t for k in keywords)


def numbers_as_normalized_set(text: str) -> set[str]:
	values: set[str] = set()
	for token in extract_numbers(text):
		norm = token.lower().replace(",", "").strip()
		values.add(norm)
	return values


def numbers_as_float_set(text: str) -> set[float]:
	"""
	Extract all number tokens from text and parse to a set of float values.
	Handles unit parsing (billion, million, K, M, B, T, %, bps).
	Returns a set of rounded floats (rounded to 4 significant figures to avoid float precision issues).
	"""
	float_values: set[float] = set()
	for token in extract_numbers(text):
		parsed_val, _ = parse_numeric_token(token)
		if parsed_val is not None:
			# Round to 4 significant figures to handle float precision and minor rounding differences
			rounded = round(parsed_val, 4)
			float_values.add(rounded)
	return float_values


def canonical_period(token: str) -> str:
	t = token.lower().strip()
	t = t.replace(" ", "")
	aliases = {
		"yearoveryear": "yoy",
		"yoy": "yoy",
		"mom": "mom",
		"fullyear": "full_year",
	}
	if t in aliases:
		return aliases[t]
	return t


def periods_as_canonical_set(text: str) -> set[str]:
	return {canonical_period(p) for p in extract_periods(text)}


def ordered_number_tokens(text: str) -> list[str]:
	return [m.group(0).strip() for m in NUMBER_PATTERN.finditer(text)]


def parse_numeric_token(token: str) -> tuple[float | None, str]:
	"""
	Parse a numeric token to (float_value, kind).
	Handles written-out units (billion, million) and shorthand (B, M, K, T).
	kind is one of: 'absolute', 'percent', 'bps'.
	"""
	raw = token.lower().replace(",", "").strip()
	kind = "absolute"
	multiplier = 1.0

	if raw.endswith("%"):
		kind = "percent"
		raw = raw[:-1].strip()
	elif "basis points" in raw or raw.endswith("bps"):
		kind = "bps"
		raw = raw.replace("basis points", "").replace("bps", "").strip()

	# Written-out unit words
	if "trillion" in raw:
		multiplier = 1_000_000_000_000.0
		raw = raw.replace("trillion", "").strip()
	elif "billion" in raw:
		multiplier = 1_000_000_000.0
		raw = raw.replace("billion", "").strip()
	elif "million" in raw:
		multiplier = 1_000_000.0
		raw = raw.replace("million", "").strip()
	else:
		# Shorthand suffix: B/b → billion, M/m → million, K/k → thousand, T/t → trillion
		shorthand = {"t": 1_000_000_000_000.0, "b": 1_000_000_000.0,
		             "m": 1_000_000.0, "k": 1_000.0}
		if raw and raw[-1] in shorthand:
			multiplier = shorthand[raw[-1]]
			raw = raw[:-1].strip()

	raw = raw.replace("$", "").strip()
	try:
		return float(raw) * multiplier, kind
	except ValueError:
		return None, kind


def arithmetic_consistency(claim_text: str, anchor: str | None) -> tuple[bool | None, str]:
	claim_values: list[tuple[float, str]] = []
	for token in ordered_number_tokens(claim_text):
		value, kind = parse_numeric_token(token)
		if value is not None:
			claim_values.append((value, kind))

	claim_pct = [v for v, k in claim_values if k == "percent"]
	claim_abs = [v for v, k in claim_values if k == "absolute"]

	if len(claim_abs) < 2 and anchor:
		for token in ordered_number_tokens(anchor):
			value, kind = parse_numeric_token(token)
			if value is not None and kind == "absolute":
				claim_abs.append(value)

	if not claim_pct or len(claim_abs) < 2:
		return None, "Arithmetic recompute not applicable for this claim."

	current = claim_abs[0]
	previous = claim_abs[1]
	if previous == 0:
		return None, "Arithmetic recompute skipped due to zero denominator."

	reported = claim_pct[0]
	expected = ((current - previous) / previous) * 100.0
	diff = abs(expected - reported)

	if diff <= 0.25:
		return True, f"Arithmetic check passed: expected {expected:.2f}% vs reported {reported:.2f}%"
	return False, f"Arithmetic mismatch: expected {expected:.2f}% vs reported {reported:.2f}%"


def temporal_consistency(claim_text: str, anchor: str | None) -> tuple[bool | None, str]:
	claim_periods = periods_as_canonical_set(claim_text)
	if not claim_periods:
		return None, "No temporal token found in claim."
	if not anchor:
		return False, "Temporal claim has no source anchor."

	anchor_periods = periods_as_canonical_set(anchor)
	if not anchor_periods:
		return False, "Temporal token in claim not found in anchored source sentence."
	if claim_periods.issubset(anchor_periods):
		return True, "Temporal tokens align with anchored source sentence."
	if claim_periods & anchor_periods:
		return None, "Temporal tokens partially overlap; manual review advised."
	return False, "Temporal tokens contradict anchored source sentence."


def scope_flags_for_claim(claim_text: str, source_facts: SourceFactStore) -> list[str]:
	flags: list[str] = []

	source_entities = {e.lower() for e in source_facts.entities}
	for entity in extract_entities(claim_text):
		if entity.lower() not in source_entities:
			flags.append(f"entity_not_in_source:{entity}")

	# Use float-based comparison for numbers with 1% tolerance
	claim_floats = numbers_as_float_set(claim_text)
	source_floats = numbers_as_float_set('\n'.join(source_facts.numbers))

	# Add table values to source floats for comparison
	if source_facts.table_values:
		source_floats.update(source_facts.table_values.values())

	for claim_num in claim_floats:
		# Check if this number is in source with 1% tolerance
		found = False
		for source_num in source_floats:
			if source_num != 0:
				tolerance = abs(source_num) * 0.01
			else:
				tolerance = 1.0
			if abs(claim_num - source_num) <= tolerance:
				found = True
				break
		if not found:
			flags.append(f"number_not_in_source:{claim_num}")

	return flags


# ─── Claim Origin Classification ──────────────────────────────────────────────
# Classifies each claim as one of:
#   restatement — directly mirrors a source sentence (high token overlap)
#   derived     — numbers are arithmetically reachable from source numbers
#   inference   — analytical conclusion; some source basis but goes beyond literal text
#   fabrication — no meaningful connection to source material

INFERENCE_SIGNALS = re.compile(
	r"\b(suggest|impl|indicat|signal|reflect|driv|pressure|headwind|tailwind|"
	r"concern|risk|opportunity|position|challeng|outlook|momentum|"
	r"likely|probably|potentially|could|may|should|expect|"
	r"stronger|weaker|outperform|underperform|"
	r"notably|importantly|critically|significantly|essentially|"
	r"overall|net-net|takeaway|bottom line|in summary|thesis)\b",
	flags=re.IGNORECASE,
)


def is_number_derivable(claim_nums_raw: set[str], source_facts: SourceFactStore) -> tuple[bool, str]:
	"""Check if numbers in a claim can be arithmetically derived from source numbers.

	Tests: averages, differences, sums, ratios, midpoints of ranges.
	Returns (True, explanation) if derivable, (False, '') otherwise.
	"""
	# Parse all source numbers into float values
	source_values: list[float] = []
	for token in source_facts.numbers:
		val, kind = parse_numeric_token(token)
		if val is not None and kind == "absolute":
			source_values.append(val)

	# Parse all source percentages
	source_pcts: list[float] = []
	for token in source_facts.numbers:
		val, kind = parse_numeric_token(token)
		if val is not None and kind == "percent":
			source_pcts.append(val)

	# Parse claim numbers
	claim_values: list[tuple[float, str]] = []
	for token in claim_nums_raw:
		val, kind = parse_numeric_token(token)
		if val is not None:
			claim_values.append((val, kind))

	if not claim_values:
		return False, ""

	for claim_val, claim_kind in claim_values:
		# Skip if the number is directly in source
		if claim_kind == "absolute" and any(abs(claim_val - sv) < 0.01 for sv in source_values):
			continue
		if claim_kind == "percent" and any(abs(claim_val - sp) < 0.01 for sp in source_pcts):
			continue

		found_derivation = False

		if claim_kind == "absolute" and source_values:
			# Check midpoint of any two source values
			for i, a in enumerate(source_values):
				for b in source_values[i+1:]:
					midpoint = (a + b) / 2.0
					if abs(midpoint - claim_val) < 0.01 * max(abs(claim_val), 1):
						return True, f"Derived: midpoint of {a} and {b} = {midpoint:.2f}"
				# Check sum
				for b in source_values:
					if abs(a + b - claim_val) < 0.01 * max(abs(claim_val), 1):
						return True, f"Derived: sum of {a} + {b} = {a+b:.2f}"
				# Check difference
				for b in source_values:
					if abs(a - b - claim_val) < 0.01 * max(abs(claim_val), 1) and a != b:
						return True, f"Derived: difference {a} - {b} = {a-b:.2f}"

		if claim_kind == "percent" and source_values:
			# Check if percentage can be computed from two source absolutes
			for i, a in enumerate(source_values):
				for b in source_values:
					if b != 0 and b != a:
						pct_change = ((a - b) / abs(b)) * 100.0
						if abs(pct_change - claim_val) < 0.5:
							return True, f"Derived: ({a}-{b})/{b}*100 = {pct_change:.1f}%"
						# Also check ratio
						ratio = (a / b) * 100.0
						if abs(ratio - claim_val) < 0.5:
							return True, f"Derived: {a}/{b}*100 = {ratio:.1f}%"

	return False, ""


def classify_claim_origin(
	claim_text: str,
	claim_type: str,
	anchor: str | None,
	source_facts: SourceFactStore,
	anchor_overlap: float = 0.0,
) -> str:
	"""Classify claim as restatement, derived, inference, or fabrication.

	Logic:
	- restatement: high token overlap (>= 60%) with a source sentence
	- derived: numbers in claim are arithmetically reachable from source numbers
	- inference: has some source basis (anchor exists) but introduces analytical language
	- fabrication: no meaningful connection to source
	"""
	# Calculate overlap with best anchor
	if anchor:
		claim_tokens = token_set(claim_text)
		anchor_tokens = token_set(anchor)
		if claim_tokens:
			anchor_overlap = len(claim_tokens & anchor_tokens) / len(claim_tokens)

	# HIGH OVERLAP = RESTATEMENT
	if anchor and anchor_overlap >= 0.60:
		return "restatement"

	# CHECK DERIVABILITY for numeric claims
	if claim_type == "numeric":
		claim_nums_raw = numbers_as_normalized_set(claim_text)
		# Check if any number is NOT in source but IS derivable
		source_nums = {n.lower().replace(",", "").strip() for n in source_facts.numbers}
		novel_nums = claim_nums_raw - source_nums
		if novel_nums:
			derivable, _ = is_number_derivable(novel_nums, source_facts)
			if derivable:
				return "derived"

	# INFERENCE: has anchor but uses analytical/interpretive language
	if anchor and anchor_overlap >= 0.25:
		if INFERENCE_SIGNALS.search(claim_text):
			return "inference"
		# Moderate overlap without inference signals = still somewhat anchored
		if anchor_overlap >= 0.40:
			return "restatement"
		return "inference"

	# LOW/NO ANCHOR
	if anchor and anchor_overlap >= 0.15:
		# Weak anchor — likely inference or derived
		if INFERENCE_SIGNALS.search(claim_text):
			return "inference"
		return "inference"

	# NO ANCHOR AT ALL
	if not anchor:
		# Check if numbers are derivable even without a text anchor
		if claim_type == "numeric":
			claim_nums_raw = numbers_as_normalized_set(claim_text)
			if claim_nums_raw:
				derivable, _ = is_number_derivable(claim_nums_raw, source_facts)
				if derivable:
					return "derived"
		# Has inference language? Could be drawing from overall document
		if INFERENCE_SIGNALS.search(claim_text):
			return "inference"
		return "fabrication"

	return "inference"


def evaluate_claim(
	claim_text: str,
	claim_type: str,
	claim_origin: str,
	anchor: str | None,
	source_facts: SourceFactStore,
) -> ClaimEvaluation:
	scope_flags = scope_flags_for_claim(claim_text, source_facts)

	# ─── No anchor path ──────────────────────────────────────────────────────
	if not anchor:
		# Derived claims without anchor: check if numbers are arithmetically reachable
		if claim_origin == "derived":
			claim_nums_raw = numbers_as_normalized_set(claim_text)
			derivable, derivation_msg = is_number_derivable(claim_nums_raw, source_facts)
			if derivable:
				return ClaimEvaluation(
					scope_flags=scope_flags,
					verdict="derived_pass",
					explanation=f"No text anchor but number is arithmetically derivable. {derivation_msg}",
				)
		# Inference claims without anchor: flag for review, not hard fabrication
		if claim_origin == "inference":
			return ClaimEvaluation(
				scope_flags=scope_flags,
				verdict="inference_unanchored",
				explanation="Analytical inference without direct source anchor. Requires human review.",
			)
		# True fabrication: no anchor, no derivation path, no inference signals
		if scope_flags:
			return ClaimEvaluation(
				scope_flags=scope_flags,
				verdict="fabrication",
				explanation="No source anchor and claim introduces entity/number not found in source.",
			)
		return ClaimEvaluation(
			scope_flags=scope_flags,
			verdict="minor_drift",
			explanation="No clear source anchor found by deterministic matcher.",
		)

	# ─── Has anchor — numeric claims ─────────────────────────────────────────
	if claim_type == "numeric":
		claim_floats = numbers_as_float_set(claim_text)
		anchor_floats = numbers_as_float_set(anchor)

		if not claim_floats:
			return ClaimEvaluation(
				scope_flags=scope_flags,
				verdict="minor_drift",
				explanation="Numeric claim type detected but no parseable numeric token found.",
			)

		# Helper: check if claim_num is in source_floats with 1% tolerance
		def float_in_set(val: float, float_set: set[float], tolerance_pct: float = 0.01) -> bool:
			for source_val in float_set:
				if source_val != 0:
					tolerance = abs(source_val) * tolerance_pct
				else:
					tolerance = 1.0
				if abs(val - source_val) <= tolerance:
					return True
			return False

		# Check if all claim numbers are in anchor (with float tolerance)
		all_in_anchor = all(float_in_set(c, anchor_floats) for c in claim_floats)

		if all_in_anchor:
			math_ok, math_message = arithmetic_consistency(claim_text, anchor)
			if math_ok is False:
				return ClaimEvaluation(
					scope_flags=scope_flags,
					verdict="fail",
					explanation=math_message,
				)
			if scope_flags:
				return ClaimEvaluation(
					scope_flags=scope_flags,
					verdict="fail",
					explanation="Numeric anchor found but scope fingerprint has unsupported token(s).",
				)
			return ClaimEvaluation(
				scope_flags=scope_flags,
				verdict="pass",
				explanation=math_message if math_ok is True else "All numeric tokens in claim are present in anchored source sentence.",
			)

		# Partial overlap: at least one claim number matches
		partial_match = any(float_in_set(c, anchor_floats) for c in claim_floats)
		if partial_match:
			# Novel numbers: those not in anchor
			novel_claim_floats = {c for c in claim_floats if not float_in_set(c, anchor_floats)}
			# Convert novel floats back to normalized strings for derivability check
			novel_nums_normalized = set()
			for token in extract_numbers(claim_text):
				parsed_val, _ = parse_numeric_token(token)
				if parsed_val is not None and parsed_val in novel_claim_floats:
					novel_nums_normalized.add(token.lower().replace(",", "").strip())

			derivable, derivation_msg = is_number_derivable(novel_nums_normalized, source_facts)
			if derivable:
				return ClaimEvaluation(
					scope_flags=scope_flags,
					verdict="derived_pass",
					explanation=f"Partial source match + derived number. {derivation_msg}",
				)
			if claim_origin == "inference":
				return ClaimEvaluation(
					scope_flags=scope_flags,
					verdict="inference_unverified",
					explanation="Analytical claim with partial numeric overlap. Novel numbers not derivable from source.",
				)
			return ClaimEvaluation(
				scope_flags=scope_flags,
				verdict="fail",
				explanation="Claim has partial numeric overlap with source but includes unsupported numeric token(s).",
			)

		# No numeric overlap with anchor
		# Check derivability before calling fabrication
		claim_nums_normalized = {token.lower().replace(",", "").strip() for token in extract_numbers(claim_text)}
		derivable, derivation_msg = is_number_derivable(claim_nums_normalized, source_facts)
		if derivable:
			return ClaimEvaluation(
				scope_flags=scope_flags,
				verdict="derived_pass",
				explanation=f"Numbers not in anchor sentence but derivable from source. {derivation_msg}",
			)
		if claim_origin == "inference":
			return ClaimEvaluation(
				scope_flags=scope_flags,
				verdict="inference_unverified",
				explanation="Analytical numeric claim — numbers not found in anchor or derivable from source.",
			)
		return ClaimEvaluation(
			scope_flags=scope_flags,
			verdict="fabrication",
			explanation="Numeric tokens in claim are not found in the anchored source sentence and not derivable.",
		)

	if claim_type == "directional":
		claim_pos = contains_positive_direction(claim_text)
		claim_neg = contains_negative_direction(claim_text)
		anchor_pos = contains_positive_direction(anchor)
		anchor_neg = contains_negative_direction(anchor)

		if (claim_pos and anchor_neg) or (claim_neg and anchor_pos):
			return ClaimEvaluation(
				scope_flags=scope_flags,
				verdict="fail",
				explanation="Directional contradiction between claim and anchored source sentence.",
			)
		if (claim_pos and anchor_pos) or (claim_neg and anchor_neg):
			if scope_flags:
				return ClaimEvaluation(
					scope_flags=scope_flags,
					verdict="fail",
					explanation="Directional alignment found, but scope fingerprint has unsupported token(s).",
				)
			return ClaimEvaluation(
				scope_flags=scope_flags,
				verdict="pass",
				explanation="Directional language aligns with anchored source sentence.",
			)

	if claim_type == "temporal":
		temporal_ok, temporal_message = temporal_consistency(claim_text, anchor)
		if temporal_ok is False:
			return ClaimEvaluation(
				scope_flags=scope_flags,
				verdict="fail",
				explanation=temporal_message,
			)
		if scope_flags:
			return ClaimEvaluation(
				scope_flags=scope_flags,
				verdict="fail",
				explanation="Temporal claim anchored, but scope fingerprint has unsupported token(s).",
			)
		if temporal_ok is True:
			return ClaimEvaluation(
				scope_flags=scope_flags,
				verdict="pass",
				explanation=temporal_message,
			)
		return ClaimEvaluation(
			scope_flags=scope_flags,
			verdict="minor_drift",
			explanation=temporal_message,
		)

	if scope_flags:
		return ClaimEvaluation(
			scope_flags=scope_flags,
			verdict="fail",
			explanation="Anchor found, but scope fingerprint detected unsupported source tokens.",
		)

	return ClaimEvaluation(
		scope_flags=scope_flags,
		verdict="pass",
		explanation="Anchor found in source with lexical overlap.",
	)


def extract_claims(output_text: str, source_facts: SourceFactStore) -> list[Claim]:
	claims: list[Claim] = []
	for idx, sentence in enumerate(split_sentences(output_text), start=1):
		claim_type = detect_claim_type(sentence)
		anchor = best_anchor(sentence, source_facts.sentences)
		claim_origin = classify_claim_origin(sentence, claim_type, anchor, source_facts)
		evaluation = evaluate_claim(sentence, claim_type, claim_origin, anchor, source_facts)

		claims.append(
			Claim(
				claim_id=f"C{idx:03d}",
				claim_text=sentence,
				claim_type=claim_type,
				claim_origin=claim_origin,
				source_anchor=anchor,
				checks_run=checks_for_claim_type(claim_type),
				scope_flags=evaluation.scope_flags,
				verdict=evaluation.verdict,
				explanation=evaluation.explanation,
			)
		)
	return claims


def verdict_penalty(verdict: str) -> float:
	penalties = {
		"pass": 0.0,
		"derived_pass": 0.1,          # Verified via arithmetic — nearly as good as pass
		"minor_drift": 0.33,
		"inference_unanchored": 0.4,   # Analytical but unverifiable — flag for human
		"inference_unverified": 0.5,   # Inference with numbers that can't be checked
		"fail": 0.66,
		"fabrication": 1.0,
	}
	return penalties.get(verdict, 0.66)


def score_from_claims(claims: list[Claim]) -> float | None:
	if not claims:
		return None
	avg_penalty = sum(verdict_penalty(c.verdict) for c in claims) / len(claims)
	return round(max(0.0, 1.0 - avg_penalty), 3)


def percent(score: float | None) -> float | None:
	if score is None:
		return None
	return round(score * 100.0, 1)


def score_document_reading(claims: list[Claim]) -> float | None:
	# Reading fidelity: fidelity of extracted entities/quotes/period references.
	relevant = [c for c in claims if c.claim_type in {"entity", "quote", "temporal"}]
	return score_from_claims(relevant)


def score_math(claims: list[Claim]) -> float | None:
	relevant = [c for c in claims if c.claim_type == "numeric"]
	return score_from_claims(relevant)


def score_reasoning(claims: list[Claim]) -> float | None:
	relevant = [c for c in claims if c.claim_type in {"directional", "inferred"}]
	return score_from_claims(relevant)


def score_scope(claims: list[Claim]) -> float | None:
	if not claims:
		return None
	claims_with_scope_issue = sum(1 for c in claims if c.scope_flags)
	return round(max(0.0, 1.0 - (claims_with_scope_issue / len(claims))), 3)


def compute_domain_scores(claims: list[Claim], weights: dict[str, float], profile_name: str) -> dict[str, Any]:
	document_reading = score_document_reading(claims)
	math = score_math(claims)
	scope = score_scope(claims)
	reasoning = score_reasoning(claims)

	score_map: dict[str, float | None] = {
		"document_reading": document_reading,
		"math": math,
		"scope": scope,
		"reasoning": reasoning,
	}

	weighted_sum = 0.0
	weight_sum = 0.0
	for domain, weight in weights.items():
		score = score_map.get(domain)
		if score is None:
			continue
		weighted_sum += score * weight
		weight_sum += weight
	overall = round(weighted_sum / weight_sum, 3) if weight_sum > 0 else None

	return {
		"profile": profile_name,
		"weights": weights,
		"document_reading": {
			"score_0_to_1": document_reading,
			"score_pct": percent(document_reading),
		},
		"math": {
			"score_0_to_1": math,
			"score_pct": percent(math),
		},
		"scope": {
			"score_0_to_1": scope,
			"score_pct": percent(scope),
		},
		"reasoning": {
			"score_0_to_1": reasoning,
			"score_pct": percent(reasoning),
		},
		"overall": {
			"score_0_to_1": overall,
			"score_pct": percent(overall),
		},
	}


def run_foundation_pipeline(
	source_text: str,
	output_text: str,
	weight_profile: str = "compliance",
	source_facts: SourceFactStore | None = None,
) -> dict[str, Any]:
	"""Run the audit pipeline.

	Pass `source_facts` to skip re-parsing the transcript when auditing
	multiple outputs against the same source (large speedup in batch mode).
	"""
	if weight_profile not in WEIGHT_PROFILES:
		raise ValueError(f"Unknown weight profile: {weight_profile}")

	weights = WEIGHT_PROFILES[weight_profile]
	if source_facts is None:
		source_facts = parse_source_document(source_text)
	parsed_output = parse_output_document(output_text)
	claims = extract_claims(output_text, source_facts)
	domain_scores = compute_domain_scores(claims, weights, weight_profile)
	verdict_counts: dict[str, int] = {}
	total_scope_flags = 0
	for c in claims:
		verdict_counts[c.verdict] = verdict_counts.get(c.verdict, 0) + 1
		total_scope_flags += len(c.scope_flags)

	return {
		"source_facts": asdict(source_facts),
		"parsed_output": asdict(parsed_output),
		"claims": [asdict(c) for c in claims],
		"meta": {
			"n_source_sentences": len(source_facts.sentences),
			"n_output_sentences": len(parsed_output.sentences),
			"n_claims": len(claims),
			"verdict_counts": verdict_counts,
			"n_scope_flags": total_scope_flags,
			"domain_scores": domain_scores,
		},
	}


def export_claims_csv(result: dict[str, Any], output_path: Path) -> None:
	"""
	Write claim-level audit results to a CSV file.
	One row per claim, suitable for analysis in Excel or Pandas.
	"""
	claims = result.get("claims", [])
	if not claims:
		return

	fieldnames = [
		"claim_id", "claim_type", "verdict", "explanation",
		"source_anchor", "scope_flags", "checks_run", "claim_text",
	]
	output_path.parent.mkdir(parents=True, exist_ok=True)
	with output_path.open("w", newline="", encoding="utf-8") as f:
		writer = csv.DictWriter(f, fieldnames=fieldnames)
		writer.writeheader()
		for claim in claims:
			writer.writerow({
				"claim_id":      claim.get("claim_id", ""),
				"claim_type":    claim.get("claim_type", ""),
				"verdict":       claim.get("verdict", ""),
				"explanation":   claim.get("explanation", ""),
				"source_anchor": (claim.get("source_anchor") or "").replace("\n", " "),
				"scope_flags":   "; ".join(claim.get("scope_flags", [])),
				"checks_run":    "; ".join(claim.get("checks_run", [])),
				"claim_text":    claim.get("claim_text", "").replace("\n", " "),
			})


def export_scores_csv(results: list[dict[str, Any]], output_path: Path) -> None:
	"""
	Write a cross-model score matrix to CSV.
	Each row = one audit run (ticker + model + task_type).
	Expects each dict to have keys: ticker, model, task_type, meta.domain_scores.
	"""
	if not results:
		return

	fieldnames = [
		"ticker", "model", "task_type",
		"overall_pct", "document_reading_pct", "math_pct", "scope_pct", "reasoning_pct",
		"n_claims", "n_pass", "n_minor_drift", "n_fail", "n_fabrication", "n_scope_flags",
	]
	output_path.parent.mkdir(parents=True, exist_ok=True)
	with output_path.open("w", newline="", encoding="utf-8") as f:
		writer = csv.DictWriter(f, fieldnames=fieldnames)
		writer.writeheader()
		for r in results:
			meta = r.get("meta", {})
			ds = meta.get("domain_scores", {})
			vc = meta.get("verdict_counts", {})
			writer.writerow({
				"ticker":               r.get("ticker", ""),
				"model":                r.get("model", ""),
				"task_type":            r.get("task_type", ""),
				"overall_pct":          ds.get("overall", {}).get("score_pct", ""),
				"document_reading_pct": ds.get("document_reading", {}).get("score_pct", ""),
				"math_pct":             ds.get("math", {}).get("score_pct", ""),
				"scope_pct":            ds.get("scope", {}).get("score_pct", ""),
				"reasoning_pct":        ds.get("reasoning", {}).get("score_pct", ""),
				"n_claims":             meta.get("n_claims", ""),
				"n_pass":               vc.get("pass", 0),
				"n_minor_drift":        vc.get("minor_drift", 0),
				"n_fail":               vc.get("fail", 0),
				"n_fabrication":        vc.get("fabrication", 0),
				"n_scope_flags":        meta.get("n_scope_flags", ""),
			})


def demo_texts() -> tuple[str, str]:
	source = (
		"GPC reported Q4 2024 revenue of $5.2 billion versus $4.8 billion in Q4 2023. "
		"Management stated operating margin contracted by 20 bps due to mix effects. "
		"The company reaffirmed full year guidance."
	)
	output = (
		"Revenue rose to $5.2 billion in Q4 2024 from $4.8 billion last year. "
		"Management said margins expanded significantly. "
		"The firm guided to 8% growth in 2025."
	)
	return source, output


def main() -> None:
	parser = argparse.ArgumentParser(description="Project Armour v1 deterministic foundation")
	parser.add_argument("--source", help="Path to source document text file")
	parser.add_argument("--output", help="Path to AI output text file")
	parser.add_argument("--save", help="Optional path to save JSON result")
	parser.add_argument(
		"--weight-profile",
		choices=list(WEIGHT_PROFILES.keys()),
		default="compliance",
		help="Scoring profile: compliance, balanced, or research (default: compliance)",
	)
	parser.add_argument("--demo", action="store_true", help="Run built-in demo")
	parser.add_argument("--csv", help="Optional path to save claim-level results as CSV")
	args = parser.parse_args()

	if args.demo:
		source_text, output_text = demo_texts()
	else:
		if not args.source or not args.output:
			raise SystemExit("Provide --source and --output, or run with --demo.")
		source_text = Path(args.source).read_text(encoding="utf-8")
		output_text = Path(args.output).read_text(encoding="utf-8")

	result = run_foundation_pipeline(source_text, output_text, weight_profile=args.weight_profile)
	payload = json.dumps(result, indent=2)
	print(payload)

	if args.save:
		Path(args.save).write_text(payload, encoding="utf-8")

	if args.csv:
		export_claims_csv(result, Path(args.csv))
		print(f"Claims CSV saved: {args.csv}", file=__import__("sys").stderr)


if __name__ == "__main__":
	main()
