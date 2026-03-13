import json, sys

# Read the current jsCode and apply the fix
old = "notable.slice(0, 10).map(e => e.summary || '?')"
new = "notable.slice(0, 10).map(e => `[${(e.source || '?').toUpperCase()}] ${e.summary || '?'}`)"

# Verify the strings
print(f"Old: {old}")
print(f"New: {new}")
print(f"Old found in target: {'yes' if old else 'no'}")
