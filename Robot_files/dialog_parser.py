"""
Dialog Engine Parser - Part A
Parses TangoChat-style dialog scripts for robot conversations
CSCI 455 Project 2
"""

import re
import logging
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)


@dataclass
class ParseError:
    """Represents a parsing error."""
    filename: str
    line_number: int
    line_content: str
    error_category: str
    message: str
    is_fatal: bool
    
    def __str__(self):
        severity = "FATAL" if self.is_fatal else "WARNING"
        return f"{severity} [{self.filename}:{self.line_number}] {self.error_category}: {self.message}\n  Line: {self.line_content.strip()}"


@dataclass
class Definition:
    """Represents a ~name: [items] definition."""
    name: str
    items: List[str]
    line_number: int


@dataclass
class Rule:
    """Represents a dialog rule (u:, u1:, u2:, etc.)."""
    level: int  # 0 for u:, 1 for u1:, 2 for u2:, etc.
    pattern: str  # The input pattern (inside first parens)
    output: str  # The output text (after second colon)
    line_number: int
    indent_level: int  # For tracking scope nesting


class DialogParser:
    """
    Parses TangoChat-style dialog script files.
    
    Part A Requirements:
    - Ignore blank lines
    - Ignore comments (# to end of line)
    - Accept inconsistent whitespace
    - Report parsing errors with filename, line number, category, fatal/non-fatal
    - Skip non-fatal errors and continue
    - Stop on fatal errors
    """
    
    def __init__(self, filename: str):
        self.filename = filename
        self.definitions: Dict[str, Definition] = {}
        self.rules: List[Rule] = []
        self.errors: List[ParseError] = []
        self.line_count = 0
        self.valid_rule_count = 0
        
    def parse_file(self, filename) -> bool:
        """
        Parse the dialog script file.
        
        Returns:
            True if parsing succeeded (no fatal errors), False otherwise
        """
        logger.info(f"Parsing dialog file: {self.filename}")
        logger.info("=" * 60)
        
        try:
            with open(self.filename, 'r', encoding='utf-8') as f:
                lines = f.readlines()
        except FileNotFoundError:
            self._add_error(0, "", "FILE_NOT_FOUND", 
                          f"Could not find file: {self.filename}", fatal=True)
            return False
        except Exception as e:
            self._add_error(0, "", "FILE_READ_ERROR", 
                          f"Error reading file: {e}", fatal=True)
            return False
        
        # Parse each line
        for line_num, line in enumerate(lines, start=1):
            self.line_count += 1
            self._parse_line(line_num, line)
        
        # Check for fatal conditions
        if not self._validate_parsed_content():
            return False
        
        # Report summary
        self._report_summary()
        return len([e for e in self.errors if e.is_fatal]) == 0
    
    def _parse_line(self, line_num: int, line: str):
        """Parse a single line from the script."""
        original_line = line
        
        # Remove comments (everything from # to end of line)
        if '#' in line:
            line = line[:line.index('#')]
        
        # Strip whitespace
        line = line.strip()
        
        # Ignore blank lines
        if not line:
            return
        
        # Try to parse as definition (~name: [...])
        if line.startswith('~'):
            self._parse_definition(line_num, original_line, line)
            return
        
        # Try to parse as rule (u:, u1:, u2:, etc.)
        if self._is_rule_line(line):
            self._parse_rule(line_num, original_line, line)
            return
        
        # Unknown line format (non-fatal)
        self._add_error(line_num, original_line, "UNKNOWN_FORMAT",
                       "Line does not match any known format (definition or rule)",
                       fatal=False)
    
    def _is_rule_line(self, line: str) -> bool:
        """Check if line starts with u:, u1:, u2:, etc."""
        pattern = r'^u\d*:'
        return bool(re.match(pattern, line))
    
    def _parse_definition(self, line_num: int, original_line: str, line: str):
        """
        Parse a definition line: ~name: [item1 item2 "quoted item"]
        """
        # Pattern: ~name: [...]
        match = re.match(r'^~(\w+)\s*:\s*\[(.+)\]', line)
        
        if not match:
            self._add_error(line_num, original_line, "INVALID_DEFINITION",
                           "Definition must be: ~name: [items]", fatal=False)
            return
        
        name = match.group(1)
        items_str = match.group(2)
        
        # Parse items (support quoted phrases)
        items = self._parse_choice_list(items_str)
        
        if not items:
            self._add_error(line_num, original_line, "EMPTY_DEFINITION",
                           f"Definition ~{name} has no items", fatal=False)
            return
        
        # Store definition
        self.definitions[name] = Definition(name, items, line_num)
        logger.info(f"Line {line_num}: Loaded definition ~{name} with {len(items)} items")
    
    def _parse_rule(self, line_num: int, original_line: str, line: str):
        """
        Parse a rule line: u:(pattern) output
        or: u1:(pattern) output, etc.
        """
        # Extract rule level (u: = 0, u1: = 1, u2: = 2, etc.)
        level_match = re.match(r'^u(\d*):', line)
        if not level_match:
            self._add_error(line_num, original_line, "INVALID_RULE_FORMAT",
                           "Rule must start with u: or u1: or u2: etc.", fatal=False)
            return
        
        level_str = level_match.group(1)
        level = int(level_str) if level_str else 0
        
        # Calculate indent level (for scope tracking)
        indent_level = len(original_line) - len(original_line.lstrip())
        
        # Extract pattern and output
        # Pattern: u:(pattern) output
        # or: u: (pattern) output (with space)
        pattern_match = re.match(r'^u\d*:\s*\((.+?)\)\s*(.+)', line)
        
        if not pattern_match and '"' not in line.find('"'):
            self._add_error(line_num, original_line, "INVALID_RULE_SYNTAX",
                           "Rule must be: u:(pattern) output", fatal=False)
            return
        else:
            pass
        
        pattern = pattern_match.group(1).strip()
        output = pattern_match.group(2).strip()
        
        if not pattern:
            self._add_error(line_num, original_line, "EMPTY_PATTERN",
                           "Rule pattern cannot be empty", fatal=False)
            return
        
        if not output:
            self._add_error(line_num, original_line, "EMPTY_OUTPUT",
                           "Rule output cannot be empty", fatal=False)
            return
        
        # Create and store rule
        rule = Rule(level, pattern, output, line_num, indent_level)
        self.rules.append(rule)
        self.valid_rule_count += 1
        
        logger.info(f"Line {line_num}: Loaded u{level if level > 0 else ''}: rule")
    
    def _parse_choice_list(self, items_str: str) -> List[str]:
        """
        Parse a choice list: [item1 item2 "quoted item"]
        Returns list of items.
        """
        items = []
        current_item = ""
        in_quotes = False
        
        for char in items_str:
            if char == '"':
                in_quotes = not in_quotes
                if not in_quotes and current_item:
                    # End of quoted item
                    items.append(current_item.strip())
                    current_item = ""
            elif char in ' \t' and not in_quotes:
                # Whitespace outside quotes = separator
                if current_item:
                    items.append(current_item.strip())
                    current_item = ""
            else:
                current_item += char
        
        # Add last item if any
        if current_item.strip():
            items.append(current_item.strip())
        
        return items
    
    def _validate_parsed_content(self) -> bool:
        """
        Validate that parsed content meets minimum requirements.
        
        Fatal conditions:
        - No valid top-level (u:) rules found
        
        Returns:
            True if content is valid, False if fatal error
        """
        # Check for at least one top-level rule
        top_level_rules = [r for r in self.rules if r.level == 0]
        
        if not top_level_rules:
            self._add_error(0, "", "NO_TOP_LEVEL_RULES",
                           "Script must contain at least one top-level u: rule",
                           fatal=True)
            return False
        
        return True
    
    def _add_error(self, line_num: int, line_content: str, category: str, 
                   message: str, fatal: bool):
        """Add a parsing error to the error list."""
        error = ParseError(
            self.filename,
            line_num,
            line_content,
            category,
            message,
            fatal
        )
        self.errors.append(error)
        
        # Log immediately
        if fatal:
            logger.error(str(error))
        else:
            logger.warning(str(error))
    
    def _report_summary(self):
        """Report parsing summary."""
        logger.info("=" * 60)
        logger.info("PARSING SUMMARY")
        logger.info("=" * 60)
        logger.info(f"File: {self.filename}")
        logger.info(f"Total lines: {self.line_count}")
        logger.info(f"Definitions loaded: {len(self.definitions)}")
        logger.info(f"Rules loaded: {self.valid_rule_count}")
        
        fatal_errors = [e for e in self.errors if e.is_fatal]
        warnings = [e for e in self.errors if not e.is_fatal]
        
        logger.info(f"Fatal errors: {len(fatal_errors)}")
        logger.info(f"Warnings (non-fatal): {len(warnings)}")
        
        if fatal_errors:
            logger.error("\nFATAL ERRORS FOUND - CANNOT RUN")
            for error in fatal_errors:
                logger.error(f"  {error}")
        elif warnings:
            logger.info(f"\n{len(warnings)} non-fatal warnings (see above)")
        else:
            logger.info("\nNo errors or warnings - ready to run!")
        
        logger.info("=" * 60)
    
    def get_summary(self) -> Dict:
        """Get parsing summary as dictionary."""
        return {
            'filename': self.filename,
            'total_lines': self.line_count,
            'definitions': len(self.definitions),
            'rules': self.valid_rule_count,
            'fatal_errors': len([e for e in self.errors if e.is_fatal]),
            'warnings': len([e for e in self.errors if not e.is_fatal]),
            'success': len([e for e in self.errors if e.is_fatal]) == 0
        }


def test_parser(filename: str):
    """Test the parser with a script file."""
    parser = DialogParser(filename)
    success = parser.parse_file()
    
    if success:
        print("\n✓ Parsing succeeded!")
        print(f"  Loaded {len(parser.definitions)} definitions")
        print(f"  Loaded {len(parser.rules)} rules")
        
        # Show some examples
        if parser.definitions:
            print("\n  Example definitions:")
            for name, defn in list(parser.definitions.items())[:3]:
                print(f"    ~{name}: {defn.items[:3]}...")
        
        if parser.rules:
            print("\n  Example rules:")
            for rule in parser.rules[:3]:
                level_str = f"u{rule.level}" if rule.level > 0 else "u"
                print(f"    {level_str}: ({rule.pattern[:40]}...) {rule.output[:40]}...")
    else:
        print("\n✗ Parsing failed - see errors above")
    
    return parser


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1:
        filename = sys.argv[1]
    else:
        filename = "testDialogFileForPractice.txt"
    
    print("=" * 60)
    print("DIALOG ENGINE PARSER - Part A")
    print("=" * 60)
    
    parser = test_parser(filename)