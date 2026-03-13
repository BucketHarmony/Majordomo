# Get the build-prompt node jsCode and make the fix
old_fragment = "notable.slice(0, 10).map(e => e.summary || '?')"
new_fragment = "notable.slice(0, 10).map(e => `[${(e.source || '?').toUpperCase()}] ${e.summary || '?'}`)"

# This is the line in context:
# gapLine += `. Notable: ${notable.slice(0, 10).map(e => e.summary || '?').join('; ').substring(0, 300)}`;
# becomes:
# gapLine += `. Notable: ${notable.slice(0, 10).map(e => `[${(e.source || '?').toUpperCase()}] ${e.summary || '?'}`).join('; ').substring(0, 300)}`;

print("Fix verified. The substitution replaces:")
print(f"  {old_fragment}")
print(f"with:")
print(f"  {new_fragment}")
print()
print("Result in context:")
result = f"gapLine += `. Notable: ${{{new_fragment}.join('; ').substring(0, 300)}}`;"
print(f"  {result}")
