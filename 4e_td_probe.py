"""
Asks TouchDesigner what an operator's parameters are actually called.

Paste into a Text DAT, set WHAT below, right-click -> Run Script. Nothing here
builds or changes anything -- it reads and prints.

This exists because every remaining unknown in 4b_touchdesigner_build.py is the
same unknown: what a parameter is called in THIS build, and which values its
menu will accept. Guessing from outside costs a rebuild per guess. One run of
this answers it for good.

    WHAT = "to_chop"       an operator that already exists next to this DAT
    WHAT = "dattoCHOP"     an operator TYPE -- makes a scratch one, reads it,
                           throws it away. Use this to look at something
                           before committing to it.

If a node has hundreds of parameters, narrow it:

    ONLY = "row col first"   only parameters whose name or label contains one
                             of these words. Leave "" for everything.

What to look at:

  - the MENU column. If the value 4b tries to set isn't in that list, that
    parameter silently kept its default, which is how a whole chain ends up
    doing something other than what the script says it does.
  - `channels` at the top, for CHOPs. A DAT to CHOP that reports 1440 channels
    of 4 samples has read the table the other way round from a DAT to CHOP that
    reports 4 channels of 1440 samples, and only one of those is a day.
"""

WHAT = "to_chop"
ONLY = ""

# ===========================================================================

try:
    import td
except ImportError:
    raise SystemExit("Paste this into a Text DAT inside TouchDesigner and run it there.")

home = me.parent()

scratch = None
o = home.op(WHAT)
if o is None:
    cls = getattr(td, WHAT, None)
    if cls is None:
        raise SystemExit(
            f'no operator called "{WHAT}" next to this DAT, and no type called that '
            f'either. Give it a node name, or a type name like "dattoCHOP".'
        )
    o = scratch = home.create(cls, "probe_scratch")
    print(f"(made a scratch {WHAT} to read, will delete it again)")

print(f"\n{o.name}   type {o.type}   family {o.family}")

try:
    print(f"inputs {len(o.inputConnectors)}   outputs {len(o.outputConnectors)}")
except Exception:
    pass

# For a CHOP, the shape is the whole story: which way round the data came in.
if o.family == "CHOP":
    try:
        o.cook(force=True)
        names = [c.name for c in o.chans()]
        shown = names[:8] + ([f"... +{len(names) - 8} more"] if len(names) > 8 else [])
        print(f"channels {len(names)} x {o.numSamples} samples at {o.rate:g} Hz")
        print(f"         {shown}")
    except Exception as e:
        print(f"channels -- couldn't read ({e})")

if o.family == "DAT":
    try:
        print(f"table    {o.numRows} rows x {o.numCols} cols")
    except Exception:
        pass

words = [w for w in ONLY.lower().split() if w]

try:
    pars = list(o.pars("*"))
except Exception:
    try:
        pars = list(o.pars())
    except Exception as e:
        raise SystemExit(f"couldn't list parameters -- {e}")


def wanted(p):
    if not words:
        return True
    hay = f"{p.name} {getattr(p, 'label', '')}".lower()
    return any(w in hay for w in words)


rows = []
for p in pars:
    if not wanted(p):
        continue
    try:
        value = p.eval()
    except Exception:
        value = "?"
    value = str(value)
    if len(value) > 30:
        value = value[:27] + "..."
    try:
        options = list(p.menuNames or [])
    except Exception:
        options = []
    menu = ", ".join(options) if options else ""
    if len(menu) > 60:
        menu = menu[:57] + "..."
    rows.append((p.name, str(getattr(p, "label", "")), value, menu))

print(f"\n{len(rows)} parameters" + (f' matching "{ONLY}"' if words else "") + "\n")
print(f"  {'name':<20} {'label':<24} {'now':<30} menu")
print(f"  {'-' * 20} {'-' * 24} {'-' * 30} {'-' * 40}")
for name, label, value, menu in rows:
    print(f"  {name:<20} {label[:24]:<24} {value:<30} {menu}")

if scratch is not None:
    scratch.destroy()
    print("\n(scratch node deleted)")

print(
    "\nCopy this whole output back. The `menu` column is what 4b needs -- every "
    "\nremaining guess in that file is a name that might not exist here."
)
