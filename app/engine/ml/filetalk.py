"""Words that point at a file of the person's own."""

import re

# The person points at a file of theirs ('this file', 'my spreadsheet', 'the attached sheet'): the words around it are
# about that file, so they never become table or column names in a written query.
FILE_RE = re.compile(r"\b(?:this|that|my|the|our|attached|uploaded|in)\s+(?:attached\s+|uploaded\s+|excel\s+|csv\s+|word\s+)?"
                     r"(?:file|files|spreadsheet|spreadsheets|workbook|sheet|sheets|excel|csv|xlsx|document|doc|docx)\b|"
                     r"\.(?:xlsx|xlsm|xls|csv|ods|docx)\b|\b(?:is|iss|meri|mere|apni)\s+(?:file|sheet|excel)\b", re.I)
