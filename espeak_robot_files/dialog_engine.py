"""
DialogEngine: TangoChat-style DSL Parser + Rule Matcher + State Machine
Implements all requirements from CSCI 455 Project 2.

Supports:
  - u: / u1: / u2: / u3: ... rules with nested scopes
  - proposal: rules (triggered via ^nextProposal etc.)
  - ~concept definitions
  - Bracket choices in input [a b "two words"] and output
  - Optional parts {word}
  - Wildcard * in patterns
  - Variable capture _ and $varName recall
  - Case-insensitive, punctuation-stripped matching
  - Action tags <action_name> extracted from output
  - State machine: BOOT -> IDLE -> IN_SCOPE(k) -> EXEC_ACTIONS
  - Safety guards: unmatched-in-scope (4 misses -> IDLE), max depth (>6 -> reset)
  - Global interrupt via reset_to_idle()
  - --seed N deterministic random output choices
"""

import re
import os
import random
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class Rule:
    """A single u:/u1:/u2:/proposal: rule parsed from the script."""
    level: int                  # 0 = top-level u:, 1 = u1:, 2 = u2:, etc. -1 = proposal
    pattern: str                # Raw pattern string (empty string for proposals)
    output: str                 # Raw output string
    children: list = field(default_factory=list)  # nested sub-rules
    line_no: int = 0

    # Runtime state
    active: bool = True         # proposals deactivate after use (unless resetOnFocus)
    used_output_index: int = 0  # for sequential bracket choices


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

class ScriptParser:
    """
    Reads a TangoChat-style .txt script and returns a list of top-level Rules
    plus a concept dictionary.

    Grammar (simplified):
      topic: ~name (props)        -- ignored for our engine, we parse rules inside
      concept:(name) [ items ]    -- or  ~name: [ items ]
      u:(pattern) output          -- top-level user rule
      u1:(pattern) output         -- sub-rule level 1
      proposal: sentence          -- proposal
      # comment
    """

    RULE_RE = re.compile(
        r'^(u(\d*)|proposal)\s*:\s*(?:\(([^)]*)\))?\s*:?\s*(.*)',
        re.IGNORECASE
    )
    CONCEPT_RE = re.compile(
        r'^(?:concept\s*:\s*\((\w+)\)|~(\w+)\s*:)\s*(.*)',
        re.IGNORECASE
    )
    TOPIC_RE = re.compile(r'^topic\s*:', re.IGNORECASE)

    def parse_file(self, filename: str):
        """
        Parse script file.
        Returns (rules, concepts, errors).
          rules   : list of top-level Rule objects
          concepts: dict name -> list of strings
          errors  : list of (line_no, message, fatal)
        """
        # Guard: ensure filename is a real path string, not a bool or other type.
        # Passing a bool to open() triggers: RuntimeWarning: bool is used as a file descriptor.
        if not isinstance(filename, (str, bytes, os.PathLike)):
            return [], {}, [(0, f"Invalid script path (expected str, got {type(filename).__name__}): {filename!r}", True)]
        filename = str(filename)
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                lines = f.readlines()
        except FileNotFoundError:
            return [], {}, [(0, f"File not found: {filename}", True)]
        except OSError as e:
            return [], {}, [(0, f"Cannot open script file '{filename}': {e}", True)]

        return self._parse_lines(lines, filename)

    def parse_string(self, text: str, source="<string>"):
        lines = text.splitlines(keepends=True)
        return self._parse_lines(lines, source)

    def _parse_lines(self, lines, source):
        concepts = {}
        errors = []
        # We'll collect (indent, Rule) pairs and then nest them
        flat_rules = []  # list of (indent_level, Rule)

        i = 0
        while i < len(lines):
            raw = lines[i]
            i += 1
            line_no = i

            # Strip comments
            line = re.sub(r'#.*', '', raw).rstrip()
            if not line.strip():
                continue

            # Measure indentation (spaces or tabs)
            stripped = line.lstrip()
            indent = len(line) - len(stripped)

            # Topic declaration — just skip
            if self.TOPIC_RE.match(stripped):
                continue

            # Concept definition
            cm = self.CONCEPT_RE.match(stripped)
            if cm:
                name = cm.group(1) or cm.group(2)
                rest = cm.group(3).strip()
                # May span multiple lines if bracket not closed
                while rest.count('[') > rest.count(']') and i < len(lines):
                    rest += ' ' + re.sub(r'#.*', '', lines[i]).strip()
                    i += 1
                items = self._parse_bracket_list(rest)
                if name:
                    concepts[name.lower()] = items
                    logger.debug(f"Concept ~{name}: {items}")
                continue

            # Rule line
            rm = self.RULE_RE.match(stripped)
            if rm:
                kind = rm.group(1).lower()     # 'u', 'u1', 'u2', ... or 'proposal'
                num_str = rm.group(2)           # '','1','2',... (None for proposal)
                pattern = (rm.group(3) or '').strip()
                output = (rm.group(4) or '').strip()

                if kind == 'proposal':
                    level = -1
                else:
                    level = int(num_str) if num_str else 0

                # Non-fatal validation: check for unbalanced brackets in output
                if output.count('[') != output.count(']'):
                    errors.append((line_no,
                        f"Non-fatal: unbalanced brackets in output: {output[:60]!r}", False))
                    logger.warning(f"{source}:{line_no}: non-fatal: unbalanced brackets in output")
                    # Still load the rule, just with the malformed output

                # Non-fatal: warn if output looks like it's missing the colon separator
                # (pattern matched but no colon found before output, and output is non-empty
                #  and doesn't start with known output chars)
                raw_after_paren = rm.group(4) or ''
                if raw_after_paren and not raw_after_paren.startswith(':') and \
                   raw_after_paren == output and ')' not in raw_after_paren[:5]:
                    # Check if the original line had u:(pat) output (no colon) - reportable
                    if re.search(r'\)\s+\w', stripped) and not re.search(r'\)\s*:', stripped):
                        errors.append((line_no,
                            f"Non-fatal: rule output missing colon separator: {stripped[:60]!r}", False))
                        logger.warning(f"{source}:{line_no}: non-fatal: missing colon before output")

                rule = Rule(level=level, pattern=pattern, output=output, line_no=line_no)
                flat_rules.append((indent, rule))
                continue

            # Unrecognised line
            errors.append((line_no, f"Unrecognised syntax: {stripped[:60]!r}", False))
            logger.warning(f"{source}:{line_no}: non-fatal parse error: {stripped[:60]!r}")

        # Nest rules by indentation
        top_rules = self._nest_rules(flat_rules, errors)

        # Fatal check: must have at least one top-level u: rule
        has_top_u = any(r.level == 0 for r in top_rules)
        has_proposal = any(r.level == -1 for r in top_rules)
        if not has_top_u and not has_proposal:
            errors.append((0, "Fatal: no valid top-level u: rules found", True))

        return top_rules, concepts, errors

    def _nest_rules(self, flat_rules, errors):
        """
        Convert flat (indent, Rule) list into a nested tree.
        Uses a stack of (indent, Rule) to attach children.
        """
        if not flat_rules:
            return []

        top_rules = []
        # stack entries: (indent, rule)
        stack = []

        for indent, rule in flat_rules:
            # Pop stack until we find a parent with smaller indent
            while stack and stack[-1][0] >= indent:
                stack.pop()

            if not stack:
                top_rules.append(rule)
            else:
                parent = stack[-1][1]
                parent.children.append(rule)

            stack.append((indent, rule))

        return top_rules

    def _parse_bracket_list(self, text: str):
        """Extract items from [ item1 item2 "multi word" ] syntax."""
        m = re.search(r'\[([^\]]*)\]', text)
        if not m:
            return [text.strip()] if text.strip() else []
        content = m.group(1)
        return self._tokenise_choices(content)

    def _tokenise_choices(self, content: str):
        """Tokenise space-separated items, respecting "quoted phrases"."""
        tokens = []
        current = ''
        in_quote = False
        for ch in content:
            if ch == '"':
                in_quote = not in_quote
                if not in_quote and current:
                    tokens.append(current.strip())
                    current = ''
            elif ch == ' ' and not in_quote:
                if current.strip():
                    tokens.append(current.strip())
                current = ''
            else:
                current += ch
        if current.strip():
            tokens.append(current.strip())
        return [t for t in tokens if t]


# ---------------------------------------------------------------------------
# Matcher helpers
# ---------------------------------------------------------------------------

def normalise(text: str) -> str:
    """Lowercase, strip basic punctuation."""
    text = text.lower()
    text = re.sub(r"[.,!?;:'\"]+", '', text)
    return text.strip()


def expand_concepts(pattern: str, concepts: dict) -> str:
    """Replace ~name with (item1|item2|...) regex alternation."""
    def replacer(m):
        name = m.group(1).lower()
        items = concepts.get(name, [name])
        alts = '|'.join(re.escape(normalise(it)) for it in items)
        return f'(?:{alts})'
    return re.sub(r'~(\w+)', replacer, pattern)


def pattern_to_regex(pattern: str, concepts: dict):
    """
    Convert a TangoChat pattern to a compiled regex.
    Returns (regex, capture_index_list) where capture_index_list maps
    capture group index -> position of _ in pattern (for variable binding).

    Strategy: work on the *normalised* raw pattern character by character,
    handling special constructs before calling re.escape on plain text.
    Concept references (~name) are expanded inline as alternation groups.
    """
    # Normalise ONLY the non-bracket parts; we handle brackets specially below.
    # We work on the raw pattern (lowercased but NOT stripped of quotes yet).
    p = pattern.lower().strip()
    # Remove basic punctuation EXCEPT inside brackets and quotes (handled per-token)
    # We'll strip . , ! ? from plain text segments only - done per character below.
    captures = []
    capture_count = [0]
    result = ''
    i = 0

    while i < len(p):
        ch = p[i]

        # ~concept reference
        if ch == '~':
            j = i + 1
            while j < len(p) and (p[j].isalnum() or p[j] == '_'):
                j += 1
            name = p[i+1:j].lower()
            items = concepts.get(name, [name])
            alts = '|'.join(re.escape(normalise(it)) for it in items)
            result += f'(?:{alts})'
            i = j
            continue

        # "quoted phrase" in pattern — match literally
        if ch == '"':
            j = p.index('"', i + 1)
            phrase = normalise(p[i+1:j])
            result += re.escape(phrase)
            i = j + 1
            continue

        # [ choices ] in input — preserve quotes for multi-word tokenisation
        if ch == '[':
            depth = 0
            end = i
            for k in range(i, len(p)):
                if p[k] == '[': depth += 1
                elif p[k] == ']':
                    depth -= 1
                    if depth == 0:
                        end = k
                        break
            inner = p[i+1:end]
            # Use the quote-aware tokeniser on the raw inner string
            items = _tokenise_choices_re(inner)
            alts = '|'.join(re.escape(normalise(it)) for it in items)
            result += f'(?:{alts})'
            i = end + 1
            continue

        # { optional } — consume optional content and the space before it
        if ch == '{':
            end = p.index('}', i)
            inner = p[i+1:end].strip()
            # Strip trailing escaped-space from result (the space before {})
            if result.endswith('\\ '):
                result = result[:-2]
            result += f'(?:\\s+{re.escape(inner)})?'
            i = end + 1
            # Keep the following space as a separator (don't consume it)
            continue

        # _ capture wildcard — may be followed by * or [choices] or ~concept
        if ch == '_':
            capture_count[0] += 1
            captures.append(capture_count[0])
            # Peek at what follows
            j = i + 1
            if j < len(p):
                next_ch = p[j]
                if next_ch == '*':
                    # _* — capture everything remaining
                    result += r'(.+)'
                    i = j + 1
                    continue
                elif next_ch == '~':
                    # _~concept — capture one of concept words
                    k = j + 1
                    while k < len(p) and (p[k].isalnum() or p[k] == '_'):
                        k += 1
                    name = p[j+1:k].lower()
                    items = concepts.get(name, [r'\w+'])
                    alts = '|'.join(re.escape(normalise(it)) for it in items)
                    result += f'({alts})'
                    i = k
                    continue
                elif next_ch == '[':
                    # _[choices] — capture one of the listed words
                    end = p.index(']', j)
                    inner = p[j+1:end]
                    items = _tokenise_choices_re(inner)
                    alts = '|'.join(re.escape(it) for it in items)
                    result += f'({alts})'
                    i = end + 1
                    continue
            # Plain _ — capture a single word
            result += r'(\S+)'
            i += 1
            continue

        # * match-any wildcard (not captured)
        if ch == '*':
            result += r'(?:.*?)'
            i += 1
            continue

        # ! forbidden word
        if ch == '!':
            j = i + 1
            while j < len(p) and p[j] not in (' ', '\t'):
                j += 1
            forbidden = p[i+1:j]
            result += f'(?!.*\\b{re.escape(forbidden)}\\b)'
            i = j
            continue

        # Regular character — escape for regex, skip punctuation
        if ch in '.,!?;:':
            i += 1
            continue
        result += re.escape(ch)
        i += 1

    try:
        regex = re.compile(r'^\s*' + result + r'\s*$', re.IGNORECASE)
        return regex, captures
    except re.error as e:
        logger.warning(f"Regex compile error for pattern {pattern!r}: {e}")
        return None, []


def _tokenise_choices_re(content: str):
    """Like ScriptParser._tokenise_choices but standalone for regex building."""
    tokens = []
    current = ''
    in_quote = False
    for ch in content:
        if ch == '"':
            in_quote = not in_quote
            if not in_quote and current:
                tokens.append(normalise(current.strip()))
                current = ''
        elif ch == ' ' and not in_quote:
            if current.strip():
                tokens.append(normalise(current.strip()))
            current = ''
        else:
            current += ch
    if current.strip():
        tokens.append(normalise(current.strip()))
    return [t for t in tokens if t]


def match_pattern(user_input: str, pattern: str, concepts: dict):
    """
    Try to match normalised user_input against pattern.
    Returns dict of captured variables {1: val, 2: val} or None if no match.
    Empty pattern (for proposals) never matches user input.
    """
    if not pattern:
        return None

    norm = normalise(user_input)
    regex, capture_positions = pattern_to_regex(pattern, concepts)  # concepts expanded inside
    if regex is None:
        return None

    m = regex.match(norm)
    if m:
        captures = {}
        for idx, pos in enumerate(capture_positions):
            captures[pos] = m.group(idx + 1)
        return captures
    return None


def resolve_output(output_template: str, variables: dict, concepts: dict, rule: Rule) -> tuple:
    """
    Resolve an output template:
      - Pick from [ choices ] (sequential on rule, random if ^rand prefix)
      - Expand ~concepts in output
      - Substitute $varName
      - Extract <action_tags>
    Returns (spoken_text, list_of_action_names).
    """
    text = output_template

    # Handle ^rand[ ] vs sequential [ ]
    use_rand = bool(re.search(r'\^rand\s*\[', text, re.IGNORECASE))
    text = re.sub(r'\^rand\s*\[', '[', text, flags=re.IGNORECASE)

    # Resolve ^first[ ] — pick first valid (non-empty-variable) option
    def resolve_first(m):
        inner = m.group(1)
        options = _split_output_choices(inner)
        for opt in options:
            resolved = _substitute_vars(opt.strip(), variables)
            if 'I don\'t know' not in resolved and '$' not in resolved:
                return resolved
        return "I don't know"

    text = re.sub(r'\^first\s*\[([^\]]*)\]', resolve_first, text, flags=re.IGNORECASE)

    # Resolve remaining [ choices ]
    def resolve_choice(m):
        inner = m.group(1)
        options = _split_output_choices(inner)
        if not options:
            return ''
        if use_rand:
            return random.choice(options).strip()
        else:
            # Sequential on the rule object
            idx = rule.used_output_index % len(options)
            rule.used_output_index += 1
            return options[idx].strip()

    text = re.sub(r'\[([^\]]*)\]', resolve_choice, text)

    # Remove unsupported ^ function calls (^nextProposal etc.) from spoken text
    # but keep them for proposal navigation logic (handled by engine)
    # We'll leave them in for now and strip before speaking
    spoken = re.sub(r'\^(?:nextProposal|previousProposal|sameProposal|goto\([^)]*\)|'
                    r'gotoRandom\([^)]*\)|gotoReactivate\([^)]*\)|'
                    r'activate\([^)]*\)|deactivate\([^)]*\)|'
                    r'clear\([^)]*\)|private|stayInScope|topicTag\([^)]*\)|'
                    r'notInEmbeddedASR|noPick|noStay|resetOnFocus|fallback|'
                    r'play\([^)]*\)|run\([^)]*\)|start\([^)]*\)|stop\([^)]*\)|'
                    r'wait\([^)]*\)|switchFocus\([^)]*\)|mode\([^)]*\)|'
                    r'rand\b)',
                    '', text, flags=re.IGNORECASE).strip()

    # Expand ~concepts in output (pick sequential item)
    def expand_concept_output(m):
        name = m.group(1).lower()
        items = concepts.get(name, [m.group(0)])
        if not items:
            return m.group(0)
        return random.choice(items)

    spoken = re.sub(r'~(\w+)', expand_concept_output, spoken)

    # Strip variable assignment expressions from spoken text ($name=value)
    spoken = re.sub(r'\$\w+=\S+', '', spoken).strip()
    spoken = re.sub(r'\s{2,}', ' ', spoken).strip()

    # Extract <action_tags>
    action_tags = re.findall(r'<(\w+)>', spoken)
    spoken = re.sub(r'<\w+>', '', spoken).strip()

    # Substitute $varName
    spoken = _substitute_vars(spoken, variables)

    return spoken, action_tags


def _split_output_choices(inner: str):
    """Split bracket content respecting quoted phrases."""
    tokens = []
    current = ''
    in_quote = False
    for ch in inner:
        if ch == '"':
            in_quote = not in_quote
            if not in_quote:
                tokens.append(current.strip())
                current = ''
        elif ch == ' ' and not in_quote:
            if current.strip():
                tokens.append(current.strip())
            current = ''
        else:
            current += ch
    if current.strip():
        tokens.append(current.strip())
    return [t for t in tokens if t]


def _substitute_vars(text: str, variables: dict) -> str:
    """Replace $varName with stored value or "I don't know"."""
    def sub(m):
        name = m.group(1)
        val = variables.get(name)
        if val is None:
            return "I don't know"
        return val
    return re.sub(r'\$(\w+)', sub, text)


def _extract_variable_assignments(output_template: str) -> dict:
    """
    Extract $name=value assignments embedded in output.
    e.g. 'OK $food=$1' -> {'food': '$1'}  (resolved later against captures)
    """
    assignments = {}
    for m in re.finditer(r'\$(\w+)=(\S+)', output_template):
        assignments[m.group(1)] = m.group(2)
    return assignments


# ---------------------------------------------------------------------------
# State machine states
# ---------------------------------------------------------------------------

class State:
    BOOT = 'BOOT'
    IDLE = 'IDLE'
    IN_SCOPE = 'IN_SCOPE'   # IN_SCOPE(k) — k stored separately
    EXEC_ACTIONS = 'EXEC_ACTIONS'


# ---------------------------------------------------------------------------
# DialogEngine
# ---------------------------------------------------------------------------

MAX_DEPTH = 6
MAX_MISSES = 4


class DialogEngine:
    """
    Main dialog engine.

    Usage:
        engine = DialogEngine("script.txt")
        result = engine.process_input("hello")
        # result = {"text": "...", "actions": [...], "state": "...", "scope_level": 0}
    """

    def __init__(self, script_path: str):
        # Validate script_path immediately so mistakes are caught with a clear message.
        # Common mistake: passing os.path.exists(...) result (True/False) or
        # init_robot() return value (True/False) instead of the filename string.
        if not isinstance(script_path, (str, bytes, os.PathLike)):
            raise TypeError(
                f"DialogEngine expects a file path string, got {type(script_path).__name__}: {script_path!r}\n"
                f"Did you accidentally pass the return value of init_robot() or os.path.exists()?"
            )
        self.script_path = str(script_path)
        self.state = State.BOOT
        self.scope_level = 0            # depth of current active scope
        self.active_rules: list = []    # currently active rule set
        self.variables: dict = {}       # $name -> value
        self.miss_count: int = 0        # consecutive unmatched inputs in scope
        self.concepts: dict = {}
        self.all_rules: list = []       # top-level rules from parse
        self._proposal_index: int = 0  # for ^nextProposal

        self._load_script()

    def _load_script(self):
        parser = ScriptParser()
        rules, concepts, errors = parser.parse_file(self.script_path)

        self.concepts = concepts

        fatal = False
        for line_no, msg, is_fatal in errors:
            if is_fatal:
                logger.error(f"FATAL [{self.script_path}:{line_no}]: {msg}")
                fatal = True
            else:
                logger.warning(f"NON-FATAL [{self.script_path}:{line_no}]: {msg}")

        if fatal:
            raise RuntimeError(f"Fatal parse errors in {self.script_path}")

        self.all_rules = rules
        self.active_rules = [r for r in rules if r.level == 0]
        self.state = State.IDLE
        logger.info(f"Loaded {len(rules)} top-level rules, {len(concepts)} concepts from {self.script_path}")

    def reset_to_idle(self, reason: str = ""):
        """Global interrupt / reset. Called externally or by safety guards."""
        logger.info(f"[STATE] -> IDLE (reason: {reason})")
        self.state = State.IDLE
        self.scope_level = 0
        self.active_rules = [r for r in self.all_rules if r.level == 0]
        self.miss_count = 0
        self._proposal_index = 0

    def process_input(self, user_text: str) -> dict:
        """
        Process one user input string.
        Returns dict: {text, actions, state, scope_level}
        """
        logger.info(f"[INPUT] {user_text!r}  state={self.state}  scope={self.scope_level}")

        # Global interrupt check
        if normalise(user_text) in ('stop', 'cancel', 'reset', 'quit'):
            self.reset_to_idle("global interrupt")
            return self._result("Stopping all actions and resetting.", [], State.IDLE, 0)

        # Try matching against active rules
        matched_rule, captures = self._find_match(user_text, self.active_rules)

        if matched_rule is None:
            return self._handle_miss(user_text)

        # Reset miss counter on successful match
        self.miss_count = 0

        # Process the matched rule
        return self._process_rule(matched_rule, captures)

    def _find_match(self, user_text: str, rules: list):
        """
        Search rules list for first matching rule.
        Returns (Rule, captures_dict) or (None, None).
        """
        for rule in rules:
            if rule.level == -1:
                continue  # proposals don't match user input
            captures = match_pattern(user_text, rule.pattern, self.concepts)
            if captures is not None:
                return rule, captures
        return None, None

    def _handle_miss(self, user_text: str) -> dict:
        """Handle an unmatched input."""
        if self.scope_level > 0:
            self.miss_count += 1
            logger.warning(f"No match in scope (miss {self.miss_count}/{MAX_MISSES})")
            if self.miss_count >= MAX_MISSES:
                logger.warning("Max misses reached — resetting to IDLE")
                self.reset_to_idle("unmatched-in-scope guard")
                return self._result("I'm not sure what you mean. Returning to start.", [], State.IDLE, 0)
            return self._result("I didn't understand that. Could you rephrase?", [], self.state, self.scope_level)
        else:
            return self._result("I didn't understand that. Could you try again?", [], State.IDLE, 0)

    def _process_rule(self, rule: Rule, captures: dict) -> dict:
        """Resolve output, update scope, extract actions."""

        # Auto-map positional captures {1: val, 2: val} to named $vars
        # The spec says: (my name is _) with output "hello $name" maps capture 1 -> 'name'
        # Find all $varName references in output (that aren't $1, $2 etc.)
        named_vars_in_output = re.findall(r'\$([a-zA-Z_]\w*)', rule.output)
        # Filter out pure positional ($1, $2) and assignment LHS ($name=...)
        assignment_lhs = set(re.findall(r'\$(\w+)=', rule.output))
        named_vars = [v for v in named_vars_in_output if not v.isdigit() and v not in assignment_lhs]
        # Map capture positions to named vars in order
        sorted_positions = sorted(captures.keys())
        for i, pos in enumerate(sorted_positions):
            if i < len(named_vars):
                self.variables[named_vars[i]] = captures[pos]
            # Always also store as positional $1, $2
            self.variables[str(pos)] = captures[pos]

        # Resolve explicit $name=$1 style assignments in output template
        assignments = _extract_variable_assignments(rule.output)
        for var_name, val_expr in assignments.items():
            if val_expr.startswith('$'):
                ref = val_expr[1:]
                try:
                    idx = int(ref)
                    self.variables[var_name] = captures.get(idx, '')
                except ValueError:
                    self.variables[var_name] = self.variables.get(ref, '')
            else:
                self.variables[var_name] = val_expr

        # Resolve output text and action tags
        spoken, raw_actions = resolve_output(rule.output, self.variables, self.concepts, rule)

        # Filter unknown action tags — warn and drop them
        known = {'head_yes', 'head_no', 'arm_raise', 'dance90'}
        actions = []
        for a in raw_actions:
            if a in known:
                actions.append(a)
            else:
                logger.warning(f"[DialogEngine] WARNING: Unknown action tag <{a}> at line {rule.line_no} — ignoring (non-fatal)")

        # Update scope based on children
        if rule.children:
            new_depth = self.scope_level + 1
            if new_depth > MAX_DEPTH:
                logger.error(f"Max nesting depth {MAX_DEPTH} exceeded — resetting")
                self.reset_to_idle("max depth guard")
                return self._result("Something went wrong. Resetting.", [], State.IDLE, 0)
            self.scope_level = new_depth
            self.active_rules = rule.children + [r for r in self.all_rules if r.level == 0]
            self.state = State.IN_SCOPE
            logger.info(f"[STATE] -> IN_SCOPE({self.scope_level}), {len(rule.children)} sub-rules active")
        else:
            # Leaf rule — stay in IDLE or pop back to top
            if self.scope_level > 0:
                # Check for ^stayInScope
                if re.search(r'\^stayInScope', rule.output, re.IGNORECASE):
                    pass  # keep current scope
                else:
                    self.scope_level = 0
                    self.active_rules = [r for r in self.all_rules if r.level == 0]
                    self.state = State.IDLE
                    logger.info("[STATE] -> IDLE (leaf rule, scope cleared)")
            else:
                self.state = State.IDLE

        # Check for proposal navigation functions
        if re.search(r'\^nextProposal', rule.output, re.IGNORECASE):
            proposal_text = self._get_next_proposal()
            if proposal_text:
                p_spoken, p_actions = resolve_output(proposal_text, self.variables, self.concepts,
                                                      Rule(level=-1, pattern='', output=proposal_text))
                spoken = (spoken + ' ' + p_spoken).strip()
                actions = actions + p_actions

        if actions:
            self.state = State.EXEC_ACTIONS

        result = self._result(spoken, actions, self.state, self.scope_level)

        # Return to IN_SCOPE or IDLE after EXEC_ACTIONS
        if self.state == State.EXEC_ACTIONS:
            if self.scope_level > 0:
                self.state = State.IN_SCOPE
            else:
                self.state = State.IDLE

        logger.info(f"[OUTPUT] text={spoken!r}  actions={actions}  state={self.state}")
        return result

    def _get_next_proposal(self) -> Optional[str]:
        """Get next available proposal output string."""
        proposals = [r for r in self.all_rules if r.level == -1 and r.active]
        if not proposals:
            return None
        proposal = proposals[0]
        proposal.active = False  # deactivate after use
        return proposal.output

    def _result(self, text, actions, state, scope_level) -> dict:
        return {
            'text': text,
            'actions': actions,
            'state': state,
            'scope_level': scope_level,
        }


# ---------------------------------------------------------------------------
# Self-test (run directly: python dialog_engine.py)
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    logging.basicConfig(level=logging.DEBUG)

    SAMPLE_SCRIPT = """
# Test script for dialog engine
topic: ~test ()

concept:(greeting) [hello hi hey]
concept:(farewell) [bye goodbye "see you"]

u:(~greeting) [Hello there! Hi human! Hey!] Nice to meet you.
u:(how are you) I am functioning at optimal capacity!
u:(my name is _*) Nice to meet you $1! $name=$1
u:(what is my name) ^first["Your name is $name" "I don't know your name yet."]
u:(talk about animals) Do you prefer cats or dogs?
    u1:(cat) Cats are very independent! <head_yes>
        u2:(yes) Indeed, very self-sufficient.
        u2:(no) Well, they can be cuddly too!
    u1:(dog) Dogs are very loyal! <head_yes>
        u2:(yes) Man's best friend! <arm_raise>
        u2:(no) But they need lots of exercise.
    u1:(neither) Neither? Interesting choice!
u:(dance) Sure! <dance90>
u:(shake your head) Okay! <head_no>
u:(nod) Sure! <head_yes>
proposal: Did you know robots dream of electric sheep?
proposal: The weather in the robot world is always optimal.
u:(next) ^nextProposal
u:(~farewell) Goodbye human! It was nice talking to you!
"""

    parser = ScriptParser()
    rules, concepts, errors = parser.parse_string(SAMPLE_SCRIPT)
    print(f"Parsed {len(rules)} top-level rules, {len(concepts)} concepts")
    for e in errors:
        print(f"  Error: {e}")

    import tempfile, os
    with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
        f.write(SAMPLE_SCRIPT)
        tmpfile = f.name

    engine = DialogEngine(tmpfile)
    os.unlink(tmpfile)

    tests = [
        "hello",
        "how are you",
        "my name is Robo",
        "what is my name",
        "talk about animals",
        "cat",
        "yes",
        "dance",
        "shake your head",
        "nod",
        "next",
        "next",
        "goodbye",
        "stop",
        "how are you",
    ]

    for t in tests:
        print(f"\n> {t}")
        r = engine.process_input(t)
        print(f"  Robot: {r['text']}")
        if r['actions']:
            print(f"  Actions: {r['actions']}")
        print(f"  State: {r['state']}  Scope: {r['scope_level']}")