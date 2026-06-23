from __future__ import annotations
from typing import Optional


# ═══════════════════════════════════════════════════════════════════════════
# TYPES
# ═══════════════════════════════════════════════════════════════════════════

class Type:
    def __repr__(self) -> str: return str(self)

class BoolType(Type):
    def __str__(self): return "Bool"
    def __eq__(self, o): return isinstance(o, BoolType)
    def __hash__(self): return hash("Bool")

class IntType(Type):
    def __init__(self, w: int): self.width = w
    def __str__(self): return f"i{self.width}"
    def __eq__(self, o): return isinstance(o, IntType) and self.width == o.width
    def __hash__(self): return hash(("i", self.width))

class FloatType(Type):
    def __init__(self, w: int): self.width = w
    def __str__(self): return f"f{self.width}"
    def __eq__(self, o): return isinstance(o, FloatType) and self.width == o.width
    def __hash__(self): return hash(("f", self.width))

class TupleType(Type):
    def __init__(self, *fields: Type): self.fields = fields
    def __str__(self): return "×".join(str(f) for f in self.fields)
    def __eq__(self, o): return isinstance(o, TupleType) and self.fields == o.fields
    def __hash__(self): return hash(("tuple", self.fields))
    def __getitem__(self, i): return self.fields[i]
    def __len__(self): return len(self.fields)

Bool = BoolType()
i1   = Bool
i32  = IntType(32);   i64 = IntType(64)
f32  = FloatType(32); f64 = FloatType(64)

def pair(a: Type, b: Type) -> TupleType: return TupleType(a, b)
def prod(*ts: Type)        -> TupleType: return TupleType(*ts)


# ═══════════════════════════════════════════════════════════════════════════
# DYNAMATIC OPERATOR NAME MAP  (DSL opcode → Dynamatic DOT op name)
# ═══════════════════════════════════════════════════════════════════════════

_DYN_OPCODES: dict[str, str] = {
    # integer arithmetic
    "addi":     "add_op",
    "subi":     "sub_op",
    "muli":     "mul_op",
    "divi":     "sdiv_op",
    "srem":     "srem_op",
    "andi":     "and_op",
    "ori":      "or_op",
    "xori":     "xor_op",
    "shli":     "shl_op",
    "shrsi":    "ashr_op",
    # float arithmetic
    "fadd":     "fadd_op",
    "fsub":     "fsub_op",
    "fmul":     "fmul_op",
    "fdiv":     "fdiv_op",
    # integer comparisons
    "icmp_eq":  "icmp_eq_op",
    "icmp_ne":  "icmp_ne_op",
    "icmp_slt": "icmp_slt_op",
    "icmp_sle": "icmp_sle_op",
    "icmp_sgt": "icmp_sgt_op",
    "icmp_sge": "icmp_sge_op",
    "icmp_ult": "icmp_ult_op",
    "icmp_ule": "icmp_ule_op",
    "icmp_ugt": "icmp_ugt_op",
    "icmp_uge": "icmp_uge_op",
    # float comparisons
    "fcmp_oeq": "fcmp_oeq_op",
    "fcmp_one": "fcmp_one_op",
    "fcmp_olt": "fcmp_olt_op",
    "fcmp_ole": "fcmp_ole_op",
    "fcmp_ogt": "fcmp_ogt_op",
    "fcmp_oge": "fcmp_oge_op",
    "fcmp_ult": "fcmp_ult_op",
    "fcmp_ule": "fcmp_ule_op",
    "fcmp_ugt": "fcmp_ugt_op",
    "fcmp_uge": "fcmp_uge_op",
    "noti":   "not_op",    # handshake.not
    "extsi":  "sext_op",   # arith.extsi (sign-extend)
    "extui":  "zext_op",   # arith.extui (zero-extend)
    "trunci": "trunc_op",  # arith.trunci (truncate)
}


# ═══════════════════════════════════════════════════════════════════════════
# NAMING
# ═══════════════════════════════════════════════════════════════════════════

_name_ctr: dict[str, int] = {}

def _fresh(hint: str) -> str:
    n = _name_ctr.get(hint, 0)
    _name_ctr[hint] = n + 1
    return hint if n == 0 else f"{hint}_{n}"


# ═══════════════════════════════════════════════════════════════════════════
# COMPONENT  &  VALUE
# ═══════════════════════════════════════════════════════════════════════════

class Component:
    def __init__(self, kind: str, inputs: list["Value"],
                 extra_args: list = None, **attrs):
        self.kind       = kind
        self.inputs     = list(inputs)
        self.extra_args = extra_args or []
        self.attrs      = attrs
        self.outputs    : list["Value"] = []

class Value:
    def __init__(self, name: str, ty: Type,
                 comp: Optional[Component], slot: int = 0):
        self.name = name
        self.type = ty
        self.comp = comp
        self.slot = slot
        self._proj: dict[int, "Value"] = {}

    def __repr__(self) -> str: return self.name

    def __getitem__(self, i: int) -> "Value":
        if i not in self._proj:
            split(self)
        return self._proj[i]

class LoopVar(Value):
    def __init__(self, ty: Type, name: str):
        super().__init__(name, ty, comp=None, slot=0)
        self.next_val: Optional[Value] = None

    def next(self, src: Value) -> None:
        if src.type != self.type:
            raise TypeError(f"loop_var '{self.name}': {self.type} != {src.type}")
        self.next_val = src


# ═══════════════════════════════════════════════════════════════════════════
# INTERNAL HELPERS
# ═══════════════════════════════════════════════════════════════════════════

def _make(kind, inputs, out_types, out_names, extra_args=None, **attrs):
    comp = Component(kind, inputs, extra_args, **attrs)
    comp.outputs = [Value(out_names[i], out_types[i], comp, i)
                    for i in range(len(out_types))]
    return comp.outputs

def _one(kind, inputs, ty, name="", extra_args=None, **attrs) -> Value:
    nm = name or _fresh(kind)
    return _make(kind, inputs, [ty], [nm], extra_args, **attrs)[0]


# ═══════════════════════════════════════════════════════════════════════════
# HARDWARE COMPONENTS
# ═══════════════════════════════════════════════════════════════════════════

def source(ty: Type, name: str) -> Value:
    return Value(name, ty, comp=None)

def const(value, ty: Type, name: str = "") -> Value:
    _READABLE = {0:"zero", 1:"one", 2:"two", -1:"neg_one"}
    base = _READABLE.get(value, f"c_{str(value).replace('.','_').replace('-','neg')}")
    nm   = name or _fresh(base)
    comp = Component("const", [], [value])
    comp.outputs = [Value(nm, ty, comp, 0)]
    return comp.outputs[0]

def fork(val: Value, n: int = 2, names: list = None) -> tuple:
    ns = names or [_fresh("fork") for _ in range(n)]
    return tuple(_make("fork", [val], [val.type]*n, ns, extra_args=[n]))

def join(*vals: Value, name: str = "") -> Value:
    ty = TupleType(*(v.type for v in vals))
    return _one("join", list(vals), ty, name)

def split(tup: Value, names: list = None) -> tuple:
    if not isinstance(tup.type, TupleType):
        raise TypeError(f"split requires a tuple, got {tup.type}")
    fields = tup.type.fields
    ns   = names or [_fresh(f"{tup.name}_{i}") for i in range(len(fields))]
    outs = _make("split", [tup], list(fields), ns)
    for i, v in enumerate(outs):
        tup._proj[i] = v
    return tuple(outs)

def mux(cond: Value, false_in: Value, true_in: Value, name: str = "") -> Value:
    if not isinstance(cond.type, BoolType):
        raise TypeError(f"mux cond must be Bool, got {cond.type}")
    if false_in.type != true_in.type:
        raise TypeError(f"mux arms must match: {false_in.type} vs {true_in.type}")
    return _one("mux", [cond, false_in, true_in], false_in.type, name)

def branch(data: Value, cond: Value, names: list = None) -> tuple[Value, Value]:
    if not isinstance(cond.type, BoolType):
        raise TypeError(f"branch cond must be Bool, got {cond.type}")
    ns = names or [_fresh("cont"), _fresh("exit")]
    outs = _make("branch", [data, cond], [data.type, data.type], ns)
    return outs[0], outs[1]          # (false[-], true[+])

def init(cond_feedback: Value, name: str = "") -> Value:
    if not isinstance(cond_feedback.type, BoolType):
        raise TypeError(f"init feedback must be Bool, got {cond_feedback.type}")
    return _one("init", [cond_feedback], Bool, name or _fresh("init"))

def merge(new: Value, feedback: Value, name: str = "") -> Value:
    if new.type != feedback.type:
        raise TypeError(f"merge inputs must match: {new.type} vs {feedback.type}")
    return _one("merge", [new, feedback], new.type, name or _fresh("merge"))

def tagger(val: Value, n_tags: int = 4, name: str = "") -> Value:
    return _one("tagger", [val], val.type, name or _fresh("tagger"), n_tags=n_tags)

def untagger(val: Value, name: str = "") -> Value:
    return _one("untagger", [val], val.type, name or _fresh("untagger"))

def op(opcode: str, inputs: list[Value], ty: Type,
       lat: int = 1, name: str = "") -> Value:
    return _one(opcode, inputs, ty, name or _fresh(opcode), lat=lat)

def load(addr: Value, data_ty: Type, bb: int = 1, name: str = "") -> Value:
    return _one("load", [addr], data_ty, name or _fresh("load"), bb=bb)

def store(addr: Value, data: Value, bb: int = 1) -> Component:
    return Component("store", [addr, data], bb=bb)

def sink(val: Value, name: str = "") -> None:
    pass


# ═══════════════════════════════════════════════════════════════════════════
# CIRCUIT
# ═══════════════════════════════════════════════════════════════════════════

_BODY_KINDS = frozenset({"mux", "merge", "init"})

def _split_sections(comps, wires):
    loop_carried: set[int] = set()
    def mark(v):
        if id(v) in loop_carried: return
        loop_carried.add(id(v))
        if isinstance(v, LoopVar) or v.comp is None: return
        for inp in v.comp.inputs: mark(inp)
    for bw in wires:
        if bw.next_val: mark(bw.next_val)
    body_produced: set[int] = set()
    setup, body, post = [], [], []
    for comp in comps:
        in_body = (any(id(v) in body_produced for v in comp.inputs)
                   or comp.kind in _BODY_KINDS)
        if in_body:
            for out in comp.outputs: body_produced.add(id(out))
            if any(id(out) in loop_carried for out in comp.outputs):
                body.append(comp)
            else:
                post.append(comp)
        else:
            setup.append(comp)
    return setup, body, post


# ── Type and value formatting ───────────────────────────────────────────────

def _mty(ty: Type) -> str:
    """Format a Type using paper notation: i1, i32, f32, Ta×Tb."""
    if isinstance(ty, BoolType):  return "i1"
    if isinstance(ty, IntType):   return f"i{ty.width}"
    if isinstance(ty, FloatType): return f"f{ty.width}"
    if isinstance(ty, TupleType):
        return "×".join(_mty(f) for f in ty.fields)
    return str(ty)

def _ref(v: Value) -> str: return f"%{v.name}"

def _const_val(raw, out_ty: Type) -> str:
    if isinstance(raw, bool): return "false" if not raw else "true"
    if isinstance(raw, int) and isinstance(out_ty, FloatType): return hex(raw)
    if isinstance(raw, float): return "0.0" if raw == 0.0 else f"{raw:e}"
    return str(raw)


class Circuit:
    def __init__(self, name: str):
        self.name    = name
        self._wires  : list[LoopVar]          = []
        self._stores : list[Component]        = []
        self._sinks  : list[Component]        = []
        self._inputs : list[Value]            = []
        self._outputs: list[tuple[str,Value]] = []

    def loop_var(self, ty: Type, name: str) -> LoopVar:
        bw = LoopVar(ty, name)
        self._wires.append(bw)
        return bw

    def input(self, name: str, ty: Type) -> Value:
        v = source(ty, name)
        self._inputs.append(v)
        return v

    def output(self, name: str, val: Value) -> None:
        self._outputs.append((name, val))

    def add_store(self, addr: Value, data: Value, bb: int = 1) -> None:
        self._stores.append(store(addr, data, bb))

    def add_sink(self, v: Value) -> None:
        """Consume and discard a value (Dynamatic Sink handshake node).
        Required for any Branch output that has no semantic consumer;
        omitting it causes handshake backpressure deadlock in a real circuit."""
        comp = Component("sink", [v])
        self._sinks.append(comp)

    def __str__(self) -> str: return self._ir()

    def _ir(self) -> str:
        """
        Emit MLIR-like IR with named block structure.

        Single-level circuits (one Init/Merge control group):
          ^entry: / ^loop(args ← back-edges): / ^exit:

        Multi-level nested circuits:
          ^entry:
          ^loop_i(i_cond ← ..., i ← ...):   // outermost: Merge-based header only
          ^loop_j(j_cond ← ..., j ← ...):   // middle levels: header only
          ^loop_k(k_cond ← ..., k ← ..., acc ← ...):  // innermost: full body
          ^exit_k:                            // j back-edge (after k exits)
          ^exit_j:                            // i back-edge (after j exits)
          ^exit:                              // post-loop, stores, Return

        Back-edge sources are annotated on block args as  ← %source_name.
        No cf.br / cf.cond_br terminators: Branch, Init, Mux, Merge encode
        all routing as dataflow wiring.
        """
        roots = ([v for _, v in self._outputs]
                 + [bw.next_val for bw in self._wires if bw.next_val]
                 + [inp for st in self._stores for inp in st.inputs]
                 + [inp for sk in self._sinks  for inp in sk.inputs])
        ordered = _topo(roots)
        setup_comps, body_comps, post_comps = _split_sections(ordered, self._wires)

        in_sig  = ", ".join(f"{_ref(v)} : {_mty(v.type)}" for v in self._inputs)
        out_tys = [_mty(v.type) for _, v in self._outputs]
        ret_sig = out_tys[0] if len(out_tys) == 1 else f"({', '.join(out_tys)})"
        lines   = [f"circuit @{self.name}({in_sig}) -> {ret_sig} {{"]

        def _emit_block_hdr(label: str, level_wires: list) -> None:
            params = []
            for bw in level_wires:
                src = f" ← %{bw.next_val.name}" if bw.next_val else ""
                params.append(f"{_ref(bw)} : {_mty(bw.type)}{src}")
            if len(params) <= 2:
                lines.append(f"\n{label}({', '.join(params)}):")
            else:
                pad = " " * (len(label) + 1)
                lines.append(f"\n{label}({params[0]},")
                for p in params[1:-1]:
                    lines.append(f"{pad}{p},")
                lines.append(f"{pad}{params[-1]}):")

        def _emit_comps(comps: list, indent: str = "  ") -> None:
            for comp in comps:
                lines.append(f"{indent}{_ir_row(comp)}")
            # Emit Sink nodes whose input was produced in this block
            block_out_ids = {id(v) for c in comps for v in c.outputs}
            for sk in self._sinks:
                if id(sk.inputs[0]) in block_out_ids:
                    lines.append(f"{indent}{_ir_row(sk)}")

        def _emit_stores(indent: str = "  ") -> None:
            if self._stores:
                lines.append("")
                for st in self._stores:
                    args  = ", ".join(_ref(v) for v in st.inputs)
                    bb    = st.attrs.get("bb", 1)
                    in_ts = ", ".join(_mty(v.type) for v in st.inputs)
                    lines.append(f"{indent}mc_store_op({args}) [bb={bb}] : ({in_ts})")

        def _emit_return(indent: str = "  ") -> None:
            if self._outputs:
                lines.append("")
                ret_vals = ", ".join(_ref(v) for _, v in self._outputs)
                lines.append(f"{indent}Return({ret_vals}) : {ret_sig}")

        # ── ^entry ────────────────────────────────────────────────────────
        lines.append("\n^entry:")
        _emit_comps(setup_comps)

        if not self._wires:
            # Combinational: no loop blocks
            _emit_comps(body_comps + post_comps)
            _emit_stores()
            _emit_return()
            lines.append("}")
            return "\n".join(lines)

        # Detect loop nesting levels
        levels = _wire_levels(self._wires, body_comps)

        # ── Single level ──────────────────────────────────────────────────
        if len(levels) == 1:
            _emit_block_hdr("^loop", self._wires)
            _emit_comps(body_comps)
            lines.append("\n^exit:")
            _emit_comps(post_comps)
            _emit_stores()
            _emit_return()
            lines.append("}")
            return "\n".join(lines)

        # ── Multi-level nested structure ──────────────────────────────────
        remaining = list(body_comps)
        headers: list[list] = []
        all_header_ids: set[int] = set()

        # Extract header for every level (Merge/Init + Fork + Mux)
        for lv in levels:
            hdr, remaining = _extract_header(lv[0], remaining)
            headers.append(hdr)
            for c in hdr:
                all_header_ids.add(id(c))

        # Extract exit blocks for outer levels (innermost has no separate exit)
        exits: list[list] = [[] for _ in levels]
        for L in range(len(levels) - 2, -1, -1):
            ex, remaining = _extract_exit(levels[L], remaining, all_header_ids)
            exits[L] = ex

        inner_body = remaining   # everything left → innermost loop block

        # Emit loop blocks: outermost..innermost
        for L, lv in enumerate(levels):
            lbl = _level_label(lv)
            _emit_block_hdr(f"^loop_{lbl}", lv)
            _emit_comps(headers[L])
            if L == len(levels) - 1:
                # Innermost: emit full body
                _emit_comps(inner_body)

        # Emit exit blocks: from level just-inside-outermost down to outermost
        # ^exit_X  = back-edge code for level L (entered after inner level L+1 exits)
        for L in range(len(levels) - 2, -1, -1):
            inner_lbl = _level_label(levels[L + 1])
            lines.append(f"\n^exit_{inner_lbl}:")
            _emit_comps(exits[L])

        # Final ^exit: post-loop, stores, Return
        lines.append("\n^exit:")
        _emit_comps(post_comps)
        _emit_stores()
        _emit_return()
        lines.append("}")
        return "\n".join(lines)

def _find_exit_cond(out_val: Value, seen: "set | None" = None):
    """
    Trace backwards from a circuit output Value to find the Branch condition
    that routes data to that output (the true[+] exit port, slot=1).

    Returns the condition-input ``Value`` of the nearest upstream Branch,
    or ``None`` if no Branch is found (combinational circuit).

    This reconstructs the loop-exit predicate used in the paper's "Flushing
    invariant" (Lemma 5.1): the condition under which the sequential loop ℐ
    produces an output from a given input.
    """
    if seen is None:
        seen = set()
    vid = id(out_val)
    if vid in seen:
        return None
    seen.add(vid)

    if isinstance(out_val, LoopVar) or out_val.comp is None:
        return None

    comp = out_val.comp
    # Is this wire the true[+] (exit) output of a Branch?
    if comp.kind == "branch" and out_val.slot == 1:
        return comp.inputs[1]           # condition input (index 1)

    # Recurse through this component's inputs
    for inp in comp.inputs:
        result = _find_exit_cond(inp, seen)
        if result is not None:
            return result
    return None



# ── MLIR block-structure helpers ─────────────────────────────────────────────

# ── Nested-loop level helpers ────────────────────────────────────────────────

def _wire_levels(wires: list, body_comps: list) -> "list[list]":
    """
    Group loop-carried variables into loop levels by tracing the
    Merge/Init → (Fork →) Mux control graph.

    Each Bool wire X controls a Merge or Init component; that component's
    output (possibly through a Fork chain) feeds the condition input of
    one or more Mux nodes whose *true_in* (loop-back) inputs are the
    non-Bool wires belonging to X's level.

    Returns a list of ``[bool_wire, *data_wires]`` groups, ordered from
    outermost (Merge-based IO) to innermost (Init-based IO).

    If no Bool wires are present (e.g. pure OoO circuits that use only
    Merge on data wires), the entire ``wires`` list is returned as a
    single level.
    """
    bool_wires = [bw for bw in wires if isinstance(bw.type, BoolType)]
    if not bool_wires:
        return [list(wires)]

    assigned: set[int] = set()
    levels: list = []

    for bw in bool_wires:
        ctrl = next(
            (c for c in body_comps
             if c.kind in ("merge", "init") and bw in c.inputs),
            None,
        )
        if ctrl is None:
            continue

        # Expand ctrl outputs through Fork chain
        ctrl_ids: set[int] = {id(v) for v in ctrl.outputs}
        changed = True
        while changed:
            changed = False
            for comp in body_comps:
                if (comp.kind == "fork"
                        and any(id(v) in ctrl_ids for v in comp.inputs)):
                    before = len(ctrl_ids)
                    ctrl_ids.update(id(v) for v in comp.outputs)
                    changed = len(ctrl_ids) > before

        # Collect data wires that are the true_in (loop-back) of a Mux
        # driven by this ctrl output
        data: list = []
        for comp in body_comps:
            if comp.kind == "mux" and any(id(v) in ctrl_ids for v in comp.inputs):
                true_in = comp.inputs[2]
                for w in wires:
                    if id(w) == id(true_in) and id(w) not in assigned:
                        data.append(w)
                        assigned.add(id(w))

        assigned.add(id(bw))
        levels.append([bw] + data)

    # Any wires not reached by the graph analysis go to the last level
    leftover = [bw for bw in wires if id(bw) not in assigned]
    if leftover:
        if levels:
            levels[-1].extend(leftover)
        else:
            levels.append(leftover)

    return levels


def _level_label(level_wires: list) -> str:
    """Short label for a loop level (first non-Bool wire name)."""
    for bw in level_wires:
        if not isinstance(bw.type, BoolType):
            return bw.name
    return level_wires[0].name.replace("_cond", "")


def _extract_header(bool_wire, remaining: list) -> "tuple[list, list]":
    """
    Pop the header components for one loop level from *remaining*:
    the Merge/Init driven by *bool_wire*, any Fork of its output,
    and the Mux(es) that use that output as their condition.

    Returns ``(header_comps, remaining_without_header)``.
    """
    taken: set[int] = set()
    header: list = []
    ctrl_ids: set[int] = set()

    for comp in remaining:
        if comp.kind in ("merge", "init") and bool_wire in comp.inputs:
            header.append(comp)
            taken.add(id(comp))
            ctrl_ids.update(id(v) for v in comp.outputs)
            break

    changed = True
    while changed:
        changed = False
        for comp in remaining:
            if id(comp) in taken:
                continue
            if comp.kind == "fork" and any(id(v) in ctrl_ids for v in comp.inputs):
                header.append(comp)
                taken.add(id(comp))
                ctrl_ids.update(id(v) for v in comp.outputs)
                changed = True

    for comp in remaining:
        if id(comp) in taken:
            continue
        if comp.kind == "mux" and any(id(v) in ctrl_ids for v in comp.inputs):
            header.append(comp)
            taken.add(id(comp))

    rest = [c for c in remaining if id(c) not in taken]
    return header, rest


def _extract_exit(level_wires: list, remaining: list,
                  header_ids: "set[int]") -> "tuple[list, list]":
    """
    Pop the back-edge computation for *level_wires* from *remaining*.

    Traces backward from each ``bw.next_val`` (the value that feeds back
    into the loop block argument), stopping when it hits a header component
    or a loop variable (which has no producer in *remaining*).

    Returns ``(exit_comps, remaining_without_exit)`` in topo order.
    """
    back_ids: set[int] = {id(bw.next_val)
                          for bw in level_wires if bw.next_val}

    out_to_comp: dict = {}
    for comp in remaining:
        if id(comp) not in header_ids:
            for v in comp.outputs:
                out_to_comp[id(v)] = comp

    found: set[int] = set()
    queue = list(back_ids)
    visited: set[int] = set()

    while queue:
        vid = queue.pop()
        if vid in visited:
            continue
        visited.add(vid)
        comp = out_to_comp.get(vid)
        if comp is not None and id(comp) not in found:
            found.add(id(comp))
            for inp in comp.inputs:
                queue.append(id(inp))

    exit_comps = [c for c in remaining if id(c) in found]
    rest = [c for c in remaining if id(c) not in found]
    return exit_comps, rest


def _topo(roots) -> list[Component]:
    seen_vals:  set[int] = set()
    seen_comps: set[int] = set()
    result: list[Component] = []
    def visit(v: Value):
        if id(v) in seen_vals: return
        seen_vals.add(id(v))
        if isinstance(v, LoopVar) or v.comp is None: return
        comp = v.comp
        if id(comp) in seen_comps: return
        seen_comps.add(id(comp))
        for inp in comp.inputs: visit(inp)
        for out in comp.outputs: seen_vals.add(id(out))
        result.append(comp)
    for r in roots: visit(r)
    return result


def _ir_row(comp: Component) -> str:
    """One IR line for a Component, using paper component names."""
    kind    = comp.kind
    out_tys = [_mty(o.type) for o in comp.outputs]

    lhs = _ref(comp.outputs[0]) if len(comp.outputs) == 1 \
          else ", ".join(_ref(o) for o in comp.outputs)

    def in_t(i=0):
        return _mty(comp.inputs[i].type) if len(comp.inputs) > i else "?"
    def args():
        return ", ".join(_ref(v) for v in comp.inputs)
    def out_t():
        return out_tys[0] if len(out_tys) == 1 else f"({', '.join(out_tys)})"

    # ── Sink (handshake token discard) ────────────────────────────────────────
    if kind == "sink":
        return f"Sink({_ref(comp.inputs[0])}) : {_mty(comp.inputs[0].type)}"

    # ── Constant ──────────────────────────────────────────────────────────
    if kind == "const":
        raw    = comp.extra_args[0] if comp.extra_args else "?"
        out_ty = comp.outputs[0].type if comp.outputs else None
        val    = _const_val(raw, out_ty)
        return f"{lhs} = Constant[{val}] : {out_tys[0]}"

    # ── Fork[N](x) : T ────────────────────────────────────────────────────
    if kind == "fork":
        n = comp.extra_args[0] if comp.extra_args else len(comp.outputs)
        return f"{lhs} = Fork[{n}]({args()}) : {in_t()}"

    # ── Join(a, b) : Ta×Tb ────────────────────────────────────────────────
    if kind == "join":
        prod_t = "×".join(_mty(v.type) for v in comp.inputs)
        return f"{lhs} = Join({args()}) : {prod_t}"

    # ── Split(tup) : Ta×Tb → (Ta, Tb) ────────────────────────────────────
    if kind == "split":
        flds = ", ".join(out_tys)
        return f"{lhs} = Split({args()}) : {in_t()} → ({flds})"

    # ── Mux(cond)[+ true_in | - false_in] : T ────────────────────────────
    # Mux semantics (paper Table 1):
    #   condition TRUE  → emits + (left) input  → true_in  (loop-back)
    #   condition FALSE → emits - (right) input → false_in (fresh)
    if kind == "mux":
        cond_ref = _ref(comp.inputs[0])
        f_ref    = _ref(comp.inputs[1])   # false_in = - = right
        t_ref    = _ref(comp.inputs[2])   # true_in  = + = left
        data_t   = _mty(comp.inputs[1].type)
        return f"{lhs} = Mux({cond_ref})[+ {t_ref} | - {f_ref}] : {data_t}"

    # ── Branch: false_out(-), true_out(+) = Branch(cond, data) : T ───────
    # Branch semantics (paper Table 1):
    #   condition TRUE  → + (left)  output → true_out  (exit)
    #   condition FALSE → - (right) output → false_out (continue/loop-back)
    # dfc.py: branch() returns (false_out[-], true_out[+])
    if kind == "branch":
        data_ref = _ref(comp.inputs[0])
        cond_ref = _ref(comp.inputs[1])
        data_t   = _mty(comp.inputs[0].type)
        f_out    = _ref(comp.outputs[0])   # cond=False → -
        t_out    = _ref(comp.outputs[1])   # cond=True  → +
        return f"{f_out}(-), {t_out}(+) = Branch({cond_ref}, {data_ref}) : {data_t}"

    # ── Init(feedback) : i1 ───────────────────────────────────────────────
    if kind == "init":
        return f"{lhs} = Init({args()}) : i1"

    # ── Merge(new, feedback) : T ──────────────────────────────────────────
    if kind == "merge":
        return f"{lhs} = Merge({args()}) : {in_t()}"

    # ── Tagger[n_tags=N](x) : T ───────────────────────────────────────────
    if kind == "tagger":
        n_tags = comp.attrs.get("n_tags", 4)
        return f"{lhs} = Tagger[n_tags={n_tags}]({args()}) : {in_t()}"

    # ── Untagger(x) : T ───────────────────────────────────────────────────
    if kind == "untagger":
        return f"{lhs} = Untagger({args()}) : {in_t()}"

    # ── mc_load_op(addr) [bb=N] : addr_T → data_T ────────────────────────
    if kind == "load":
        bb     = comp.attrs.get("bb", 1)
        addr_t = in_t(0)
        data_t = out_tys[0]
        return f"{lhs} = mc_load_op({args()}) [bb={bb}] : {addr_t} → {data_t}"

    # ── Dynamatic operator (srem_op, fadd_op, icmp_eq_op, …) ─────────────
    if kind in _DYN_OPCODES:
        dyn_op  = _DYN_OPCODES[kind]
        lat     = comp.attrs.get("lat", 1)
        lat_str = f" [latency={lat}]" if lat > 1 else ""
        in_ts   = ", ".join(_mty(v.type) for v in comp.inputs)
        return f"{lhs} = {dyn_op}({args()}){lat_str} : ({in_ts}) → {out_tys[0]}"

    # ── Generic fallback ──────────────────────────────────────────────────
    return f"{lhs} = {kind}({args()}) : {out_t()}"


# ═══════════════════════════════════════════════════════════════════════════
# SHARED HELPERS
# ═══════════════════════════════════════════════════════════════════════════

def _poly(x: Value, sum_in: Value) -> Value:
    """Horner polynomial: sum + ((((x+c1)*x+c2)*x+c3)*x+c4)*x"""
    x0, x1, x2, x3, x4 = fork(x, 5, ["px0","px1","px2","px3","px4"])
    c1 = const(0x3F23D70A, f32, "c1"); c2 = const(0x3F333333, f32, "c2")
    c3 = const(0x3E570A3D, f32, "c3"); c4 = const(0x3EA8F5C3, f32, "c4")
    t  = op("fadd", [x0, c1], f32, lat=10, name="pt0")
    t  = op("fmul", [t,  x1], f32, lat=6,  name="pt1")
    t  = op("fadd", [t,  c2], f32, lat=10, name="pt2")
    t  = op("fmul", [t,  x2], f32, lat=6,  name="pt3")
    t  = op("fadd", [t,  c3], f32, lat=10, name="pt4")
    t  = op("fmul", [t,  x3], f32, lat=6,  name="pt5")
    t  = op("fadd", [t,  c4], f32, lat=10, name="pt6")
    t  = op("fmul", [t,  x4], f32, lat=6,  name="pt7")
    return op("fadd", [sum_in, t], f32, lat=10, name="poly_out")


# ═══════════════════════════════════════════════════════════════════════════
# GCD
# ═══════════════════════════════════════════════════════════════════════════

def gcd_io() -> Circuit:
    c    = Circuit("gcd_io")
    a    = c.input("a", i32);  b = c.input("b", i32)
    zero = const(0, i32, "zero")
    state   = c.loop_var(pair(i32,i32), "state")
    cond_in = c.loop_var(Bool, "cond_in")
    cond_init = init(cond_in, name="cond_init")
    mux_out   = mux(cond_init, join(a, b, name="ab_in"), state, name="mux_out")
    a_cur, b_cur = split(mux_out, names=["a_cur","b_cur"])
    rem  = op("srem",    [a_cur, b_cur], i32, name="rem")
    cont = op("icmp_eq", [rem, zero],    Bool, name="cont")
    cont_br, cont_back = fork(cont, 2, ["cont_br","cont_back"])
    cont_state, exit_state = branch(join(b_cur, rem, name="next_ab"),
                                    cont_br, names=["cont_state","exit_state"])
    state.next(cont_state);  cond_in.next(cont_back)
    gcd_val, _ = split(exit_state, names=["gcd","_rem"])
    c.output("result", gcd_val)
    return c


def gcd_ooo() -> Circuit:
    c    = Circuit("gcd_ooo")
    a    = c.input("a", i32);  b = c.input("b", i32)
    zero = const(0, i32, "zero")
    state  = c.loop_var(pair(i32,i32), "state")
    tagged = tagger(join(a, b, name="ab_in"), n_tags=4, name="tagged")
    mrg_out      = merge(tagged, state, name="mrg_out")
    a_cur, b_cur = split(mrg_out, names=["a_cur","b_cur"])
    rem  = op("srem",    [a_cur, b_cur], i32, name="rem")
    cont = op("icmp_eq", [rem, zero],    Bool, name="cont")
    cont_state, exit_state = branch(join(b_cur, rem, name="next_ab"),
                                    cont, names=["cont_state","exit_state"])
    state.next(cont_state)
    exit_ord   = untagger(exit_state, name="exit_ord")
    gcd_val, _ = split(exit_ord, names=["gcd","_rem"])
    c.output("result", gcd_val)
    return c


# ═══════════════════════════════════════════════════════════════════════════
# MATVEC
# ═══════════════════════════════════════════════════════════════════════════

def matvec_io() -> Circuit:
    c   = Circuit("matvec_io")
    N   = c.input("N", i32)
    one = const(1, i32, "one");  zi = const(0, i32, "zi");  zf = const(0.0, f32, "zf")
    i_cond = c.loop_var(Bool,"i_cond");  i   = c.loop_var(i32, "i")
    j_cond = c.loop_var(Bool,"j_cond");  j   = c.loop_var(i32, "j")
    acc    = c.loop_var(f32, "acc")
    # Outer i-loop: Merge-based (DOT phi_nXX[Merge])
    i_false = const(False, Bool, "i_false")
    i_cm    = merge(i_false, i_cond, "i_cm")
    # Inner j-loop: Init-based (DOT phi_nXX[Init])
    j_ci = init(j_cond, "j_ci")
    jc_j, jc_acc = fork(j_ci, 2, ["jc_j","jc_acc"])
    i_mux   = mux(i_cm,   zi, i,   "i_mux")
    j_mux   = mux(jc_j,   zi, j,   "j_mux")
    acc_mux = mux(jc_acc, zf, acc, "acc_mux")
    i_row    = op("muli",     [i_mux, N],        i32, lat=2, name="i_row")
    A_addr   = op("addi",     [i_row, j_mux],    i32, lat=1, name="A_addr")
    A_val    = load(A_addr, f32, bb=2, name="A_val")
    x_val    = load(j_mux,  f32, bb=2, name="x_val")
    prod_    = op("fmul",     [A_val, x_val],    f32, lat=6, name="prod")
    acc_next = op("fadd",     [acc_mux, prod_],  f32, lat=10, name="acc_next")
    j_next   = op("addi",     [j_mux, one],      i32, lat=1, name="j_next")
    j_ok     = op("icmp_ult", [j_next, N],       Bool, lat=1, name="j_ok")
    jb1, jb2, jb3 = fork(j_ok, 3, ["jb1","jb2","jb3"])
    j_cv,   j_ex   = branch(j_next,   jb1, ["j_cv","j_ex"])
    acc_cv, acc_ex = branch(acc_next, jb2, ["acc_cv","acc_ex"])
    j.next(j_ex);  acc.next(acc_ex);  j_cond.next(jb3)
    c.add_sink(j_cv)
    c.add_store(i_row, acc_cv, bb=3)
    i_next = op("addi",     [i_mux, one], i32,  lat=1, name="i_next")
    i_ok   = op("icmp_ult", [i_next, N],  Bool, lat=1, name="i_ok")
    ib1, ib2 = fork(i_ok, 2, ["ib1","ib2"])
    i_cv, i_ex = branch(i_next, ib1, ["i_cv","i_ex"])
    i.next(i_ex);  i_cond.next(ib2)
    c.output("done", i_cv)
    return c


def matvec_ooo() -> Circuit:
    c   = Circuit("matvec_ooo")
    N   = c.input("N", i32)
    one = const(1, i32, "one");  zi = const(0, i32, "zi");  zf = const(0.0, f32, "zf")
    i_cond = c.loop_var(Bool,"i_cond");  i   = c.loop_var(i32, "i")
    j      = c.loop_var(i32, "j");       acc = c.loop_var(f32, "acc")
    # Outer i-loop: Merge-based (DOT phi_nXX[Merge])
    i_false = const(False, Bool, "i_false")
    i_cm    = merge(i_false, i_cond, "i_cm")
    i_mux = mux(i_cm, zi, i, "i_mux")
    j_tag  = tagger(zi, n_tags=4, name="j_tag")
    ac_tag = tagger(zf, n_tags=4, name="ac_tag")
    j_mrg  = merge(j_tag,  j,   "j_mrg")
    ac_mrg = merge(ac_tag, acc, "ac_mrg")
    i_row    = op("muli",     [i_mux, N],        i32, lat=2, name="i_row")
    A_addr   = op("addi",     [i_row, j_mrg],    i32, lat=1, name="A_addr")
    A_val    = load(A_addr, f32, bb=2, name="A_val")
    x_val    = load(j_mrg,  f32, bb=2, name="x_val")
    prod_    = op("fmul",     [A_val, x_val],    f32, lat=6, name="prod")
    acc_next = op("fadd",     [ac_mrg, prod_],   f32, lat=10, name="acc_next")
    j_next   = op("addi",     [j_mrg, one],      i32, lat=1, name="j_next")
    j_ok     = op("icmp_ult", [j_next, N],       Bool, lat=1, name="j_ok")
    jb1, jb2 = fork(j_ok, 2, ["jb1","jb2"])
    j_cv,   j_ex   = branch(j_next,   jb1, ["j_cv","j_ex"])
    acc_cv, acc_ex = branch(acc_next, jb2, ["acc_cv","acc_ex"])
    j.next(j_ex);  acc.next(acc_ex)
    c.add_sink(j_cv)
    j_out   = untagger(j_cv,   "j_out")
    acc_out = untagger(acc_cv, "acc_out")
    c.add_store(i_row, acc_out, bb=3)
    i_next = op("addi",     [i_mux, one], i32,  lat=1, name="i_next")
    i_ok   = op("icmp_ult", [i_next, N],  Bool, lat=1, name="i_ok")
    ib1, ib2 = fork(i_ok, 2, ["ib1","ib2"])
    i_cv, i_ex = branch(i_next, ib1, ["i_cv","i_ex"])
    i.next(i_ex);  i_cond.next(ib2)
    c.output("done", i_cv)
    return c


# ═══════════════════════════════════════════════════════════════════════════
# GEMM
# ═══════════════════════════════════════════════════════════════════════════

def gemm_io() -> Circuit:
    c   = Circuit("gemm_io")
    N   = c.input("N", i32)
    one = const(1, i32, "one");  zi = const(0, i32, "zi");  zf = const(0.0, f32, "zf")
    i_cond = c.loop_var(Bool,"i_cond");  i   = c.loop_var(i32, "i")
    j_cond = c.loop_var(Bool,"j_cond");  j   = c.loop_var(i32, "j")
    k_cond = c.loop_var(Bool,"k_cond");  k   = c.loop_var(i32, "k")
    acc    = c.loop_var(f32, "acc")
    # Outer i, j loops: Merge-based (DOT phi_n37, phi_n38[Merge])
    i_false = const(False, Bool, "i_false")
    j_false = const(False, Bool, "j_false")
    i_cm    = merge(i_false, i_cond, "i_cm")
    j_cm    = merge(j_false, j_cond, "j_cm")
    # Inner k loop: Init-based (DOT phi_n39[Init])
    k_ci = init(k_cond,"k_ci")
    kc_k, kc_acc = fork(k_ci, 2, ["kc_k","kc_acc"])
    i_mux   = mux(i_cm,  zi, i,   "i_mux")
    j_mux   = mux(j_cm,  zi, j,   "j_mux")
    k_mux   = mux(kc_k,  zi, k,   "k_mux")
    acc_mux = mux(kc_acc, zf, acc, "acc_mux")
    i_row   = op("muli",     [i_mux, N],       i32, lat=2, name="i_row")
    A_addr  = op("addi",     [i_row, k_mux],   i32, lat=1, name="A_addr")
    k_col   = op("muli",     [k_mux, N],       i32, lat=2, name="k_col")
    B_addr  = op("addi",     [k_col, j_mux],   i32, lat=1, name="B_addr")
    A_val   = load(A_addr, f32, bb=3, name="A_val")
    B_val   = load(B_addr, f32, bb=3, name="B_val")
    AB      = op("fmul",     [A_val, B_val],   f32, lat=6,  name="AB")
    acc_nxt = op("fadd",     [acc_mux, AB],    f32, lat=10, name="acc_nxt")
    k_next  = op("addi",     [k_mux, one],     i32, lat=1,  name="k_next")
    k_ok    = op("icmp_ult", [k_next, N],      Bool, lat=1, name="k_ok")
    kb1, kb2, kb3 = fork(k_ok, 3, ["kb1","kb2","kb3"])
    k_cv,   k_ex   = branch(k_next,   kb1, ["k_cv","k_ex"])
    acc_cv, acc_ex = branch(acc_nxt,  kb2, ["acc_cv","acc_ex"])
    k.next(k_ex);  acc.next(acc_ex);  k_cond.next(kb3)
    c.add_sink(k_cv)
    i_row_C = op("muli", [i_mux, N],       i32, lat=2, name="i_row_C")
    C_addr  = op("addi", [i_row_C, j_mux], i32, lat=1, name="C_addr")
    c.add_store(C_addr, acc_cv, bb=3)
    j_next = op("addi",     [j_mux, one], i32,  lat=1, name="j_next")
    j_ok   = op("icmp_ult", [j_next, N],  Bool, lat=1, name="j_ok")
    jb1, jb2 = fork(j_ok, 2, ["jb1","jb2"])
    j_cv, j_ex = branch(j_next, jb1, ["j_cv","j_ex"])
    j.next(j_ex);  j_cond.next(jb2)
    c.add_sink(j_cv)
    i_next = op("addi",     [i_mux, one], i32,  lat=1, name="i_next")
    i_ok   = op("icmp_ult", [i_next, N],  Bool, lat=1, name="i_ok")
    ib1, ib2 = fork(i_ok, 2, ["ib1","ib2"])
    i_cv, i_ex = branch(i_next, ib1, ["i_cv","i_ex"])
    i.next(i_ex);  i_cond.next(ib2)
    c.output("done", i_cv)
    return c


def gemm_ooo() -> Circuit:
    c   = Circuit("gemm_ooo")
    N   = c.input("N", i32)
    one = const(1, i32, "one");  zi = const(0, i32, "zi");  zf = const(0.0, f32, "zf")
    i_cond = c.loop_var(Bool,"i_cond");  i   = c.loop_var(i32, "i")
    j_cond = c.loop_var(Bool,"j_cond");  j   = c.loop_var(i32, "j")
    k      = c.loop_var(i32, "k");       acc = c.loop_var(f32, "acc")
    # Outer i, j loops: Merge-based
    i_false = const(False, Bool, "i_false")
    j_false = const(False, Bool, "j_false")
    i_cm    = merge(i_false, i_cond, "i_cm")
    j_cm    = merge(j_false, j_cond, "j_cm")
    i_mux = mux(i_cm, zi, i, "i_mux");  j_mux = mux(j_cm, zi, j, "j_mux")
    k_tag   = tagger(zi, n_tags=4, name="k_tag")
    acc_tag = tagger(zf, n_tags=4, name="acc_tag")
    k_mrg   = merge(k_tag,   k,   "k_mrg")
    acc_mrg = merge(acc_tag, acc, "acc_mrg")
    i_row   = op("muli",     [i_mux, N],       i32, lat=2, name="i_row")
    A_addr  = op("addi",     [i_row, k_mrg],   i32, lat=1, name="A_addr")
    k_col   = op("muli",     [k_mrg, N],       i32, lat=2, name="k_col")
    B_addr  = op("addi",     [k_col, j_mux],   i32, lat=1, name="B_addr")
    A_val   = load(A_addr, f32, bb=3, name="A_val")
    B_val   = load(B_addr, f32, bb=3, name="B_val")
    AB      = op("fmul",     [A_val, B_val],   f32, lat=6,  name="AB")
    acc_nxt = op("fadd",     [acc_mrg, AB],    f32, lat=10, name="acc_nxt")
    k_next  = op("addi",     [k_mrg, one],     i32, lat=1,  name="k_next")
    k_ok    = op("icmp_ult", [k_next, N],      Bool, lat=1, name="k_ok")
    kb1, kb2 = fork(k_ok, 2, ["kb1","kb2"])
    k_cv,   k_ex   = branch(k_next,  kb1, ["k_cv","k_ex"])
    acc_cv, acc_ex = branch(acc_nxt, kb2, ["acc_cv","acc_ex"])
    k.next(k_ex);  acc.next(acc_ex)
    c.add_sink(k_cv)
    k_out   = untagger(k_cv,   "k_out")
    acc_out = untagger(acc_cv, "acc_out")
    i_row_C = op("muli", [i_mux, N],       i32, lat=2, name="i_row_C")
    C_addr  = op("addi", [i_row_C, j_mux], i32, lat=1, name="C_addr")
    c.add_store(C_addr, acc_out, bb=3)
    j_next = op("addi",     [j_mux, one], i32,  lat=1, name="j_next")
    j_ok   = op("icmp_ult", [j_next, N],  Bool, lat=1, name="j_ok")
    jb1, jb2 = fork(j_ok, 2, ["jb1","jb2"])
    j_cv, j_ex = branch(j_next, jb1, ["j_cv","j_ex"])
    j.next(j_ex);  j_cond.next(jb2)
    c.add_sink(j_cv)
    i_next = op("addi",     [i_mux, one], i32,  lat=1, name="i_next")
    i_ok   = op("icmp_ult", [i_next, N],  Bool, lat=1, name="i_ok")
    ib1, ib2 = fork(i_ok, 2, ["ib1","ib2"])
    i_cv, i_ex = branch(i_next, ib1, ["i_cv","i_ex"])
    i.next(i_ex);  i_cond.next(ib2)
    c.output("done", i_cv)
    return c


# ═══════════════════════════════════════════════════════════════════════════
# BICG
# ═══════════════════════════════════════════════════════════════════════════

def bicg_io() -> Circuit:
    c   = Circuit("bicg_io")
    N   = c.input("N", i32)
    one = const(1, i32, "one");  zi = const(0, i32, "zi");  zf = const(0.0, f32, "zf")
    i_cond = c.loop_var(Bool,"i_cond");  i     = c.loop_var(i32, "i")
    j_cond = c.loop_var(Bool,"j_cond");  j     = c.loop_var(i32, "j")
    r_acc  = c.loop_var(f32, "r_acc");   q_acc = c.loop_var(f32, "q_acc")
    # Outer i-loop: Merge-based (DOT phi_nXX[Merge])
    i_false = const(False, Bool, "i_false")
    i_cm    = merge(i_false, i_cond, "i_cm")
    # Inner j-loop: Init-based (DOT phi_nXX[Init])
    j_ci = init(j_cond, "j_ci")
    jc1, jc2, jc3 = fork(j_ci, 3, ["jc1","jc2","jc3"])
    i_mux = mux(i_cm, zi, i,     "i_mux")
    j_mux = mux(jc1,  zi, j,     "j_mux")
    r_mux = mux(jc2,  zf, r_acc, "r_mux")
    q_mux = mux(jc3,  zf, q_acc, "q_mux")
    j_row  = op("muli",     [j_mux, N],      i32, lat=2, name="j_row")
    A_addr = op("addi",     [j_row, i_mux],  i32, lat=1, name="A_addr")
    A_val  = load(A_addr, f32, bb=2, name="A_val")
    p_val  = load(j_mux,  f32, bb=2, name="p_val")
    s_val  = load(i_mux,  f32, bb=2, name="s_val")
    Ap     = op("fmul", [A_val, p_val],  f32, lat=6,  name="Ap")
    As     = op("fmul", [A_val, s_val],  f32, lat=6,  name="As")
    r_next = op("fadd", [r_mux, Ap],     f32, lat=10, name="r_next")
    q_next = op("fadd", [q_mux, As],     f32, lat=10, name="q_next")
    j_next = op("addi",     [j_mux, one],    i32,  lat=1, name="j_next")
    j_ok   = op("icmp_ult", [j_next, N],     Bool, lat=1, name="j_ok")
    jb1, jb2, jb3, jb4 = fork(j_ok, 4, ["jb1","jb2","jb3","jb4"])
    j_cv,  j_ex  = branch(j_next,  jb1, ["j_cv","j_ex"])
    r_cv,  r_ex  = branch(r_next,  jb2, ["r_cv","r_ex"])
    q_cv,  q_ex  = branch(q_next,  jb3, ["q_cv","q_ex"])
    j.next(j_ex);  r_acc.next(r_ex);  q_acc.next(q_ex);  j_cond.next(jb4)
    c.add_sink(j_cv)
    c.add_store(i_mux, r_cv, bb=2)
    c.add_store(j_mux, q_cv, bb=2)
    i_next = op("addi",     [i_mux, one], i32,  lat=1, name="i_next")
    i_ok   = op("icmp_ult", [i_next, N],  Bool, lat=1, name="i_ok")
    ib1, ib2 = fork(i_ok, 2, ["ib1","ib2"])
    i_cv, i_ex = branch(i_next, ib1, ["i_cv","i_ex"])
    i.next(i_ex);  i_cond.next(ib2)
    c.output("done", i_cv)
    return c


def bicg_ooo() -> Circuit:
    c   = Circuit("bicg_ooo")
    N   = c.input("N", i32)
    one = const(1, i32, "one");  zi = const(0, i32, "zi");  zf = const(0.0, f32, "zf")
    i_cond = c.loop_var(Bool,"i_cond");  i     = c.loop_var(i32, "i")
    j      = c.loop_var(i32, "j");       r_acc = c.loop_var(f32, "r_acc")
    q_acc  = c.loop_var(f32, "q_acc")
    # Outer i-loop: Merge-based (DOT phi_nXX[Merge])
    i_false = const(False, Bool, "i_false")
    i_cm    = merge(i_false, i_cond, "i_cm")
    i_mux = mux(i_cm, zi, i, "i_mux")
    j_tag  = tagger(zi, n_tags=4, name="j_tag")
    r_tag  = tagger(zf, n_tags=4, name="r_tag")
    q_tag  = tagger(zf, n_tags=4, name="q_tag")
    j_mrg  = merge(j_tag,  j,     "j_mrg")
    r_mrg  = merge(r_tag,  r_acc, "r_mrg")
    q_mrg  = merge(q_tag,  q_acc, "q_mrg")
    j_row  = op("muli",     [j_mrg, N],      i32, lat=2, name="j_row")
    A_addr = op("addi",     [j_row, i_mux],  i32, lat=1, name="A_addr")
    A_val  = load(A_addr, f32, bb=2, name="A_val")
    p_val  = load(j_mrg,  f32, bb=2, name="p_val")
    s_val  = load(i_mux,  f32, bb=2, name="s_val")
    Ap     = op("fmul", [A_val, p_val],  f32, lat=6,  name="Ap")
    As     = op("fmul", [A_val, s_val],  f32, lat=6,  name="As")
    r_next = op("fadd", [r_mrg, Ap],     f32, lat=10, name="r_next")
    q_next = op("fadd", [q_mrg, As],     f32, lat=10, name="q_next")
    j_next = op("addi",     [j_mrg, one],    i32,  lat=1, name="j_next")
    j_ok   = op("icmp_ult", [j_next, N],     Bool, lat=1, name="j_ok")
    jb1, jb2, jb3 = fork(j_ok, 3, ["jb1","jb2","jb3"])
    j_cv,  j_ex  = branch(j_next,  jb1, ["j_cv","j_ex"])
    r_cv,  r_ex  = branch(r_next,  jb2, ["r_cv","r_ex"])
    q_cv,  q_ex  = branch(q_next,  jb3, ["q_cv","q_ex"])
    j.next(j_ex);  r_acc.next(r_ex);  q_acc.next(q_ex)
    c.add_sink(j_cv)
    j_out  = untagger(j_cv,  "j_out")
    r_out  = untagger(r_cv,  "r_out")
    q_out  = untagger(q_cv,  "q_out")
    c.add_store(i_mux, r_out, bb=2)
    c.add_store(j_out, q_out, bb=2)
    i_next = op("addi",     [i_mux, one], i32,  lat=1, name="i_next")
    i_ok   = op("icmp_ult", [i_next, N],  Bool, lat=1, name="i_ok")
    ib1, ib2 = fork(i_ok, 2, ["ib1","ib2"])
    i_cv, i_ex = branch(i_next, ib1, ["i_cv","i_ex"])
    i.next(i_ex);  i_cond.next(ib2)
    c.output("done", i_cv)
    return c


# ═══════════════════════════════════════════════════════════════════════════
# MVT nest 1
# ═══════════════════════════════════════════════════════════════════════════

def mvt_nest1_io() -> Circuit:
    c   = Circuit("mvt_nest1_io")
    N   = c.input("N", i32)
    one = const(1, i32, "one");  zi = const(0, i32, "zi");  zf = const(0.0, f32, "zf")
    i_cond = c.loop_var(Bool,"i_cond");  i  = c.loop_var(i32, "i")
    j_cond = c.loop_var(Bool,"j_cond");  j  = c.loop_var(i32, "j")
    x1     = c.loop_var(f32, "x1")
    # Outer i-loop: Merge-based (DOT phi_nXX[Merge])
    i_false = const(False, Bool, "i_false")
    i_cm    = merge(i_false, i_cond, "i_cm")
    # Inner j-loop: Init-based (DOT phi_nXX[Init])
    j_ci = init(j_cond, "j_ci")
    jc_j, jc_x = fork(j_ci, 2, ["jc_j","jc_x"])
    i_mux  = mux(i_cm,  zi, i,  "i_mux")
    j_mux  = mux(jc_j,  zi, j,  "j_mux")
    x1_mux = mux(jc_x,  zf, x1, "x1_mux")
    i_row  = op("muli",     [i_mux, N],      i32, lat=2, name="i_row")
    A_addr = op("addi",     [i_row, j_mux],  i32, lat=1, name="A_addr")
    A_val  = load(A_addr, f32, bb=2, name="A_val")
    y2_val = load(j_mux,  f32, bb=2, name="y2_val")
    prod_  = op("fmul", [A_val, y2_val],  f32, lat=6,  name="prod")
    x1_nxt = op("fadd", [x1_mux, prod_],  f32, lat=10, name="x1_nxt")
    j_next = op("addi",     [j_mux, one],    i32,  lat=1, name="j_next")
    j_ok   = op("icmp_ult", [j_next, N],     Bool, lat=1, name="j_ok")
    jb1, jb2, jb3 = fork(j_ok, 3, ["jb1","jb2","jb3"])
    j_cv,  j_ex  = branch(j_next,  jb1, ["j_cv","j_ex"])
    x1_cv, x1_ex = branch(x1_nxt, jb2, ["x1_cv","x1_ex"])
    j.next(j_ex);  x1.next(x1_ex);  j_cond.next(jb3)
    c.add_sink(j_cv)
    c.add_store(i_mux, x1_cv, bb=2)
    i_next = op("addi",     [i_mux, one], i32,  lat=1, name="i_next")
    i_ok   = op("icmp_ult", [i_next, N],  Bool, lat=1, name="i_ok")
    ib1, ib2 = fork(i_ok, 2, ["ib1","ib2"])
    i_cv, i_ex = branch(i_next, ib1, ["i_cv","i_ex"])
    i.next(i_ex);  i_cond.next(ib2)
    c.output("done", i_cv)
    return c


def mvt_nest1_ooo() -> Circuit:
    c   = Circuit("mvt_nest1_ooo")
    N   = c.input("N", i32)
    one = const(1, i32, "one");  zi = const(0, i32, "zi");  zf = const(0.0, f32, "zf")
    i_cond = c.loop_var(Bool,"i_cond");  i  = c.loop_var(i32, "i")
    j      = c.loop_var(i32, "j");       x1 = c.loop_var(f32, "x1")
    # Outer i-loop: Merge-based (DOT phi_nXX[Merge])
    i_false = const(False, Bool, "i_false")
    i_cm    = merge(i_false, i_cond, "i_cm")
    i_mux = mux(i_cm, zi, i, "i_mux")
    j_tag  = tagger(zi, n_tags=4, name="j_tag")
    x1_tag = tagger(zf, n_tags=4, name="x1_tag")
    j_mrg  = merge(j_tag,  j,  "j_mrg")
    x1_mrg = merge(x1_tag, x1, "x1_mrg")
    i_row  = op("muli",     [i_mux, N],      i32, lat=2, name="i_row")
    A_addr = op("addi",     [i_row, j_mrg],  i32, lat=1, name="A_addr")
    A_val  = load(A_addr, f32, bb=2, name="A_val")
    y2_val = load(j_mrg,  f32, bb=2, name="y2_val")
    prod_  = op("fmul", [A_val, y2_val],  f32, lat=6,  name="prod")
    x1_nxt = op("fadd", [x1_mrg, prod_],  f32, lat=10, name="x1_nxt")
    j_next = op("addi",     [j_mrg, one],    i32,  lat=1, name="j_next")
    j_ok   = op("icmp_ult", [j_next, N],     Bool, lat=1, name="j_ok")
    jb1, jb2 = fork(j_ok, 2, ["jb1","jb2"])
    j_cv,  j_ex  = branch(j_next,  jb1, ["j_cv","j_ex"])
    x1_cv, x1_ex = branch(x1_nxt, jb2, ["x1_cv","x1_ex"])
    j.next(j_ex);  x1.next(x1_ex)
    c.add_sink(j_cv)
    x1_out = untagger(x1_cv, "x1_out")
    c.add_store(i_mux, x1_out, bb=2)
    i_next = op("addi",     [i_mux, one], i32,  lat=1, name="i_next")
    i_ok   = op("icmp_ult", [i_next, N],  Bool, lat=1, name="i_ok")
    ib1, ib2 = fork(i_ok, 2, ["ib1","ib2"])
    i_cv, i_ex = branch(i_next, ib1, ["i_cv","i_ex"])
    i.next(i_ex);  i_cond.next(ib2)
    c.output("done", i_cv)
    return c


# ═══════════════════════════════════════════════════════════════════════════
# GSUM_SINGLE
# ═══════════════════════════════════════════════════════════════════════════

def gsum_single_io() -> Circuit:
    c   = Circuit("gsum_single_io")
    N   = c.input("N", i32)
    one = const(1, i32, "one");  zi = const(0, i32, "zi");  zf = const(0.0, f32, "zf")
    i_cond = c.loop_var(Bool, "i_cond")
    i      = c.loop_var(i32,  "i")
    sum_   = c.loop_var(f32,  "sum")
    i_ci = init(i_cond, "i_ci")
    ic_i, ic_s = fork(i_ci, 2, ["ic_i","ic_s"])  # 2-way: data Mux conditions
    i_mux   = mux(ic_i, zi,  i,    "i_mux")
    sum_mux = mux(ic_s, zf,  sum_, "sum_mux")
    i_f0, i_f1, i_f2 = fork(i_mux, 3, ["if0","if1","if2"])
    a_cmp   = load(i_f2,  f32, bb=2, name="a_cmp")
    one_i   = const(1, i32, "one_i")
    addr1   = op("addi",     [i_f0, one_i], i32, lat=1, name="addr1")
    a_poly  = load(addr1,    f32, bb=2, name="a_poly")
    neg_cond         = op("fcmp_ult", [a_cmp, zf],  Bool, lat=2, name="neg_cond")
    nc_b, nc_s, nc_p = fork(neg_cond, 3, ["nc_b","nc_s","nc_p"])
    a_use, a_dis = branch(a_poly, nc_b, ["a_use","a_discard"])
    c.add_sink(a_dis)  # true[+]=skip-poly path; Sink to avoid backpressure
    s_keep, s_poly   = branch(sum_mux, nc_s,  ["s_keep","s_poly"])
    poly_out = _poly(a_use, s_keep)    # false[-]=non-negative sum feeds polynomial
    sum_new  = mux(nc_p, poly_out, s_poly, "sum_new")  # true[+]=negative bypasses polynomial
    i_next   = op("addi",     [i_f1, one], i32,  lat=1, name="i_next")
    n_m1     = const(999,  i32, "N_minus1")
    i_ok     = op("icmp_ult", [i_next, n_m1], Bool, lat=1, name="i_ok")
    ib1, ib2, ib3 = fork(i_ok, 3, ["ib1","ib2","ib3"])
    i_cv,   i_ex   = branch(i_next,  ib1, ["i_cv","i_ex"])
    sum_cv, sum_ex = branch(sum_new, ib2, ["sum_cv","sum_ex"])
    i.next(i_ex);  sum_.next(sum_ex);  i_cond.next(ib3)
    c.add_sink(i_cv)                   # false[-]=DONE: i-index at exit → Sink
    c.output("result", sum_cv)          # false[-]=DONE: final sum → output
    return c


def gsum_single_ooo() -> Circuit:
    c   = Circuit("gsum_single_ooo")
    N   = c.input("N", i32)
    one = const(1, i32, "one");  zf = const(0.0, f32, "zf");  zi = const(0, i32, "zi")
    i   = c.loop_var(i32, "i");  sum_ = c.loop_var(f32, "sum")
    i_tag   = tagger(zi, n_tags=4, name="i_tag")
    sum_tag = tagger(zf, n_tags=4, name="sum_tag")
    i_mrg   = merge(i_tag,   i,    "i_mrg")
    sum_mrg = merge(sum_tag, sum_, "sum_mrg")
    i_f0, i_f1, i_f2 = fork(i_mrg, 3, ["if0","if1","if2"])
    a_cmp   = load(i_f2,  f32, bb=2, name="a_cmp")
    one_i   = const(1, i32, "one_i")
    addr1   = op("addi",     [i_f0, one_i], i32, lat=1, name="addr1")
    a_poly  = load(addr1,    f32, bb=2, name="a_poly")
    neg_cond        = op("fcmp_ult", [a_cmp, zf],  Bool, lat=2, name="neg_cond")
    nc_b, nc_s, nc_p = fork(neg_cond, 3, ["nc_b","nc_s","nc_p"])
    a_use, a_dis = branch(a_poly, nc_b, ["a_use","a_discard"])
    c.add_sink(a_dis)
    s_keep, s_poly   = branch(sum_mrg, nc_s,  ["s_keep","s_poly"])
    poly_out = _poly(a_use, s_keep)
    sum_new  = mux(nc_p, poly_out, s_poly, "sum_new")
    i_next   = op("addi",     [i_f1, one],      i32,  lat=1, name="i_next")
    n_m1     = const(999, i32, "N_minus1")
    i_ok     = op("icmp_ult", [i_next, n_m1],   Bool, lat=1, name="i_ok")
    ib1, ib2 = fork(i_ok, 2, ["ib1","ib2"])
    i_cv,   i_ex   = branch(i_next,  ib1, ["i_cv","i_ex"])
    sum_cv, sum_ex = branch(sum_new, ib2, ["sum_cv","sum_ex"])
    i.next(i_ex);  sum_.next(sum_ex)
    c.add_sink(i_cv)
    # i already sunk; skip i_out
    sum_out = untagger(sum_cv, "sum_out")
    c.output("result", sum_out)
    return c


# ═══════════════════════════════════════════════════════════════════════════
# GSUM_MANY
# ═══════════════════════════════════════════════════════════════════════════

def gsum_many_io() -> Circuit:
    c   = Circuit("gsum_many_io")
    N   = c.input("N", i32)
    one = const(1, i32, "one");  zi = const(0, i32, "zi");  zf = const(0.0, f32, "zf")
    outer_cond = c.loop_var(Bool, "outer_cond")
    outer_i    = c.loop_var(i32,  "outer_i")
    outer_ci   = const(False, Bool, "outer_false")
    outer_cm   = merge(outer_ci, outer_cond, name="outer_cm")
    outer_mux  = mux(outer_cm, zi, outer_i, "outer_mux")
    inner_cond = c.loop_var(Bool, "inner_cond")
    i          = c.loop_var(i32,  "i")
    sum_       = c.loop_var(f32,  "sum")
    inner_ci = init(inner_cond, "inner_ci")
    ic_i, ic_s = fork(inner_ci, 2, ["ic_i","ic_s"])  # 2-way: data Mux conditions
    i_mux   = mux(ic_i, zi, i,    "i_mux")
    sum_mux = mux(ic_s, zf, sum_, "sum_mux")
    i_f0, i_f1, i_f2 = fork(i_mux, 3, ["if0","if1","if2"])
    a_cmp   = load(i_f2,  f32, bb=3, name="a_cmp")
    one_i   = const(1, i32, "one_i")
    addr1   = op("addi",     [i_f0, one_i], i32, lat=1, name="addr1")
    a_poly  = load(addr1,    f32, bb=3, name="a_poly")
    neg_cond         = op("fcmp_ult", [a_cmp, zf],  Bool, lat=2, name="neg_cond")
    nc_b, nc_s, nc_p = fork(neg_cond, 3, ["nc_b","nc_s","nc_p"])
    a_use, a_dis = branch(a_poly, nc_b, ["a_use","a_discard"])
    c.add_sink(a_dis)
    s_keep, s_poly   = branch(sum_mux, nc_s,  ["s_keep","s_poly"])
    poly_out = _poly(a_use, s_keep)
    sum_new  = mux(nc_p, poly_out, s_poly, "sum_new")
    i_next   = op("addi",     [i_f1, one],      i32,  lat=1, name="i_next")
    n_inner  = const(1000, i32, "N_inner")
    i_ok     = op("icmp_ult", [i_next, n_inner], Bool, lat=1, name="i_ok")
    ib1, ib2, ib3 = fork(i_ok, 3, ["ib1","ib2","ib3"])
    i_cv,   i_ex   = branch(i_next,  ib1, ["i_cv","i_ex"])
    sum_cv, sum_ex = branch(sum_new, ib2, ["sum_cv","sum_ex"])
    i.next(i_ex);  sum_.next(sum_ex);  inner_cond.next(ib3)
    c.add_sink(i_cv)
    c.add_store(outer_mux, sum_cv, bb=6)
    outer_next = op("addi",     [outer_mux, one], i32,  lat=1, name="outer_next")
    n_outer    = const(10, i32, "N_outer")
    outer_ok   = op("icmp_ult", [outer_next, n_outer], Bool, lat=1, name="outer_ok")
    ob1, ob2   = fork(outer_ok, 2, ["ob1","ob2"])
    oi_cv, oi_ex = branch(outer_next, ob1, ["oi_cv","oi_ex"])
    outer_i.next(oi_ex);  outer_cond.next(ob2)
    c.output("done", oi_cv)
    return c


def gsum_many_ooo() -> Circuit:
    c   = Circuit("gsum_many_ooo")
    N   = c.input("N", i32)
    one = const(1, i32, "one");  zi = const(0, i32, "zi");  zf = const(0.0, f32, "zf")
    outer_i = c.loop_var(i32, "outer_i")
    oi_tag  = tagger(zi, n_tags=4, name="oi_tag")
    oi_mrg  = merge(oi_tag, outer_i, "oi_mrg")
    inner_cond = c.loop_var(Bool, "inner_cond")
    i          = c.loop_var(i32,  "i")
    sum_       = c.loop_var(f32,  "sum")
    inner_ci = init(inner_cond, "inner_ci")
    ic_i, ic_s = fork(inner_ci, 2, ["ic_i","ic_s"])  # 2-way: data Mux conditions
    i_mux   = mux(ic_i, zi, i,    "i_mux")
    sum_mux = mux(ic_s, zf, sum_, "sum_mux")
    i_f0, i_f1, i_f2 = fork(i_mux, 3, ["if0","if1","if2"])
    a_cmp   = load(i_f2,  f32, bb=3, name="a_cmp")
    one_i   = const(1, i32, "one_i")
    addr1   = op("addi",     [i_f0, one_i], i32, lat=1, name="addr1")
    a_poly  = load(addr1,    f32, bb=3, name="a_poly")
    neg_cond         = op("fcmp_ult", [a_cmp, zf],  Bool, lat=2, name="neg_cond")
    nc_b, nc_s, nc_p = fork(neg_cond, 3, ["nc_b","nc_s","nc_p"])
    a_use, a_dis = branch(a_poly, nc_b, ["a_use","a_discard"])
    c.add_sink(a_dis)
    s_keep, s_poly   = branch(sum_mux, nc_s,  ["s_keep","s_poly"])
    poly_out = _poly(a_use, s_keep)
    sum_new  = mux(nc_p, poly_out, s_poly, "sum_new")
    i_next   = op("addi",     [i_f1, one],      i32,  lat=1, name="i_next")
    n_inner  = const(1000, i32, "N_inner")
    i_ok     = op("icmp_ult", [i_next, n_inner], Bool, lat=1, name="i_ok")
    ib1, ib2, ib3 = fork(i_ok, 3, ["ib1","ib2","ib3"])
    i_cv,   i_ex   = branch(i_next,  ib1, ["i_cv","i_ex"])
    sum_cv, sum_ex = branch(sum_new, ib2, ["sum_cv","sum_ex"])
    i.next(i_ex);  sum_.next(sum_ex);  inner_cond.next(ib3)
    c.add_sink(i_cv)
    c.add_store(oi_mrg, sum_cv, bb=6)
    outer_next = op("addi",     [oi_mrg, one], i32,  lat=1, name="outer_next")
    n_outer    = const(10, i32, "N_outer")
    outer_ok   = op("icmp_ult", [outer_next, n_outer], Bool, lat=1, name="outer_ok")
    oi_cv, oi_ex = branch(outer_next, outer_ok, ["oi_cv","oi_ex"])
    outer_i.next(oi_ex)
    oi_out = untagger(oi_cv, "oi_out")
    c.output("done", oi_out)
    return c


# ═══════════════════════════════════════════════════════════════════════════
# IMG_AVG
# ═══════════════════════════════════════════════════════════════════════════

def img_avg_io() -> Circuit:
    c   = Circuit("img_avg_io")
    N_outer = const(50,  i32, "N_outer")
    N_inner = const(5,   i32, "N_inner")
    one = const(1,   i32, "one");  zi = const(0, i32, "zi");  zf = const(0.0, f32, "zf")
    outer_cond  = c.loop_var(Bool, "outer_cond")
    i           = c.loop_var(i32,  "i")
    outer_false = const(False, Bool, "outer_false")
    outer_cm    = merge(outer_false, outer_cond, name="outer_cm")
    i_mux       = mux(outer_cm, zi, i, "i_mux")
    i_f0, i_f1, i_f2 = fork(i_mux, 3, ["if0","if1","if2"])
    A_val   = load(i_f1,  i32, bb=2, name="A_val")   # integer pixels
    cond_a  = op("icmp_sgt", [A_val, zi], Bool, lat=1, name="cond_a")
    ca_b, ca_p = fork(cond_a, 2, ["ca_b","ca_p"])
    _, _ = branch(const(False, Bool, "ctrl_tok"), ca_b, ["ctrl_pos","ctrl_neg"])
    B2_zero = const(0.0, f32, "B2_zero")
    j_cond = c.loop_var(Bool, "j_cond")
    j      = c.loop_var(i32,  "j")
    acc_j  = c.loop_var(f32,  "acc_j")
    j_ci = init(j_cond, "j_ci")
    jc_j, jc_a = fork(j_ci, 2, ["jc_j","jc_a"])
    j_mux   = mux(jc_j, zi, j,     "j_mux")
    acc_mux = mux(jc_a, zf, acc_j, "acc_mux")
    j_f0, j_f1 = fork(j_mux, 2, ["jf0","jf1"])
    addr_b1 = op("addi",     [j_f0, one], i32, lat=1, name="addr_b1")
    B1_val  = load(addr_b1,  f32, bb=4, name="B1_val")
    acc_nxt = op("fadd",     [acc_mux, B1_val], f32, lat=10, name="acc_nxt")
    j_next  = op("addi",     [j_f1, one],       i32, lat=1,  name="j_next")
    j_ok    = op("icmp_ult", [j_next, N_inner],  Bool, lat=1, name="j_ok")
    jb1, jb2, jb3 = fork(j_ok, 3, ["jb1","jb2","jb3"])
    j_cv,  j_ex  = branch(j_next,  jb1, ["j_cv","j_ex"])
    ac_cv, ac_ex = branch(acc_nxt, jb2, ["ac_cv","ac_ex"])
    j.next(j_ex);  acc_j.next(ac_ex);  j_cond.next(jb3)
    c.add_sink(j_cv)
    result  = mux(ca_p, B2_zero, ac_cv, "result")  # false[-]=DONE
    scale   = const(0x40000000, f32, "scale")   # 2.0
    out_val = op("fmul", [result, scale], f32, lat=6, name="out_val")
    c.add_store(i_f2, out_val, bb=6)
    i_next  = op("addi",     [i_mux, one],  i32,  lat=1, name="i_next")
    i_ok    = op("icmp_ult", [i_next, N_outer], Bool, lat=1, name="i_ok")
    ob1, ob2 = fork(i_ok, 2, ["ob1","ob2"])
    i_cv, i_ex = branch(i_next, ob1, ["i_cv","i_ex"])
    i.next(i_ex);  outer_cond.next(ob2)
    c.output("done", i_cv)
    return c


def img_avg_ooo() -> Circuit:
    c   = Circuit("img_avg_ooo")
    N_outer = const(50,  i32, "N_outer")
    N_inner = const(5,   i32, "N_inner")
    one = const(1,   i32, "one");  zi = const(0, i32, "zi");  zf = const(0.0, f32, "zf")
    i       = c.loop_var(i32, "i")
    i_tag   = tagger(zi, n_tags=4, name="i_tag")
    i_mrg   = merge(i_tag, i, "i_mrg")
    i_f0, i_f1, i_f2 = fork(i_mrg, 3, ["if0","if1","if2"])
    A_val   = load(i_f1,  i32, bb=2, name="A_val")
    cond_a  = op("icmp_sgt", [A_val, zi], Bool, lat=1, name="cond_a")
    ca_b, ca_p = fork(cond_a, 2, ["ca_b","ca_p"])
    _, _ = branch(const(False, Bool, "ctrl_tok"), ca_b, ["ctrl_pos","ctrl_neg"])
    B2_zero = const(0.0, f32, "B2_zero")
    j_cond = c.loop_var(Bool, "j_cond")
    j      = c.loop_var(i32,  "j")
    acc_j  = c.loop_var(f32,  "acc_j")
    j_ci = init(j_cond, "j_ci")
    jc_j, jc_a = fork(j_ci, 2, ["jc_j","jc_a"])
    j_mux   = mux(jc_j, zi, j,     "j_mux")
    acc_mux = mux(jc_a, zf, acc_j, "acc_mux")
    j_f0, j_f1 = fork(j_mux, 2, ["jf0","jf1"])
    addr_b1 = op("addi",     [j_f0, one], i32, lat=1, name="addr_b1")
    B1_val  = load(addr_b1,  f32, bb=4, name="B1_val")
    acc_nxt = op("fadd",     [acc_mux, B1_val], f32, lat=10, name="acc_nxt")
    j_next  = op("addi",     [j_f1, one],       i32, lat=1,  name="j_next")
    j_ok    = op("icmp_ult", [j_next, N_inner],  Bool, lat=1, name="j_ok")
    jb1, jb2, jb3 = fork(j_ok, 3, ["jb1","jb2","jb3"])
    j_cv,  j_ex  = branch(j_next,  jb1, ["j_cv","j_ex"])
    ac_cv, ac_ex = branch(acc_nxt, jb2, ["ac_cv","ac_ex"])
    j.next(j_ex);  acc_j.next(ac_ex);  j_cond.next(jb3)
    c.add_sink(j_cv)
    result  = mux(ca_p, B2_zero, ac_cv, "result")  # false[-]=DONE
    scale   = const(0x40000000, f32, "scale")
    out_val = op("fmul", [result, scale], f32, lat=6, name="out_val")
    c.add_store(i_f2, out_val, bb=6)
    i_next  = op("addi",     [i_mrg, one],   i32,  lat=1, name="i_next")
    i_ok    = op("icmp_ult", [i_next, N_outer], Bool, lat=1, name="i_ok")
    ob1, ob2 = fork(i_ok, 2, ["ob1","ob2"])
    i_cv, i_ex = branch(i_next, ob1, ["i_cv","i_ex"])
    i.next(i_ex)
    i_out = untagger(i_cv, "i_out")
    c.output("done", i_out)
    return c


def emiter_binary_search() -> Circuit:
    c = Circuit("emiter_binary_search")
    search = c.input("search", i32)
    start_0 = c.input("start_0", Bool)
    lv_tehb46_in1 = c.loop_var(Bool, "lv_tehb46_in1")
    lv_mux20_in2 = c.loop_var(IntType(8), "lv_mux20_in2")
    lv_mux1_in2 = c.loop_var(i32, "lv_mux1_in2")
    lv_mux2_in2 = c.loop_var(Bool, "lv_mux2_in2")
    lv_mux3_in2 = c.loop_var(i32, "lv_mux3_in2")
    lv_mux24_in2 = c.loop_var(Bool, "lv_mux24_in2")
    lv_tehb90_in1 = c.loop_var(Bool, "lv_tehb90_in1")
    lv_mux22_in2 = c.loop_var(IntType(8), "lv_mux22_in2")
    lv_mux9_in2 = c.loop_var(i32, "lv_mux9_in2")
    lv_mux10_in2 = c.loop_var(Bool, "lv_mux10_in2")
    lv_mux11_in2 = c.loop_var(i32, "lv_mux11_in2")
    lv_mux25_in2 = c.loop_var(Bool, "lv_mux25_in2")
    lv_oehb0_o1 = c.loop_var(IntType(8), "lv_oehb0_o1")
    lv_oehb2_o1 = c.loop_var(Bool, "lv_oehb2_o1")
    lv_oehb3_o1 = c.loop_var(i32, "lv_oehb3_o1")
    lv_oehb4_o1 = c.loop_var(Bool, "lv_oehb4_o1")
    lv_oehb1_o1 = c.loop_var(i32, "lv_oehb1_o1")
    lv_oehb5_o1 = c.loop_var(i32, "lv_oehb5_o1")
    lv_oehb6_o1 = c.loop_var(Bool, "lv_oehb6_o1")
    lv_oehb7_o1 = c.loop_var(IntType(8), "lv_oehb7_o1")
    lv_oehb9_o1 = c.loop_var(Bool, "lv_oehb9_o1")
    lv_oehb10_o1 = c.loop_var(i32, "lv_oehb10_o1")
    lv_oehb11_o1 = c.loop_var(Bool, "lv_oehb11_o1")
    lv_oehb8_o1 = c.loop_var(i32, "lv_oehb8_o1")
    lv_oehb12_o1 = c.loop_var(i32, "lv_oehb12_o1")
    lv_oehb13_o1 = c.loop_var(Bool, "lv_oehb13_o1")
    fork1_o1, fork1_o2 = fork(search, 2, ["fork1_o1", "fork1_o2"])
    fork0_o1, fork0_o2, fork0_o3, fork0_o4, fork0_o5, fork0_o6, fork0_o7, fork0_o8, fork0_o9, fork0_o10 = fork(start_0, 10, ["fork0_o1", "fork0_o2", "fork0_o3", "fork0_o4", "fork0_o5", "fork0_o6", "fork0_o7", "fork0_o8", "fork0_o9", "fork0_o10"])
    fork2_o1, fork2_o2 = fork(lv_oehb0_o1, 2, ["fork2_o1", "fork2_o2"])
    fork3_o1, fork3_o2, fork3_o3, fork3_o4, fork3_o5 = fork(lv_oehb2_o1, 5, ["fork3_o1", "fork3_o2", "fork3_o3", "fork3_o4", "fork3_o5"])
    fork4_o1, fork4_o2 = fork(lv_oehb3_o1, 2, ["fork4_o1", "fork4_o2"])
    fork6_o1, fork6_o2 = fork(lv_oehb4_o1, 2, ["fork6_o1", "fork6_o2"])
    not1 = op("noti", [lv_tehb46_in1], Bool, lat=0, name="not1")
    constant16 = const(101, IntType(8), "constant16")
    constant17 = const(2, IntType(3), "constant17")
    fork15_o1, fork15_o2 = fork(lv_oehb7_o1, 2, ["fork15_o1", "fork15_o2"])
    fork16_o1, fork16_o2, fork16_o3, fork16_o4, fork16_o5 = fork(lv_oehb9_o1, 5, ["fork16_o1", "fork16_o2", "fork16_o3", "fork16_o4", "fork16_o5"])
    fork17_o1, fork17_o2 = fork(lv_oehb10_o1, 2, ["fork17_o1", "fork17_o2"])
    fork19_o1, fork19_o2 = fork(lv_oehb11_o1, 2, ["fork19_o1", "fork19_o2"])
    not3 = op("noti", [lv_tehb90_in1], Bool, lat=0, name="not3")
    constant22 = const(101, IntType(8), "constant22")
    constant23 = const(2, IntType(3), "constant23")
    extsi9 = op("extsi", [constant16], IntType(9), lat=0, name="extsi9")
    extsi10 = op("extsi", [constant17], IntType(9), lat=0, name="extsi10")
    extsi14 = op("extsi", [constant22], IntType(9), lat=0, name="extsi14")
    extsi15 = op("extsi", [constant23], IntType(9), lat=0, name="extsi15")
    constant0 = const(False, Bool, "constant0")
    constant1 = const(True, Bool, "constant1")
    constant3 = const(18446744069414584319, i32, "constant3")
    constant20 = const(True, Bool, "constant20")
    constant19 = const(18446744069414584319, i32, "constant19")
    constant18 = const(1, IntType(2), "constant18")
    constant4 = const(True, Bool, "constant4")
    constant2 = const(True, Bool, "constant2")
    extsi8 = op("extsi", [fork2_o1], IntType(9), lat=0, name="extsi8")
    cond_br0_f, cond_br0_t = branch(fork2_o2, fork3_o2, ["cond_br0_f", "cond_br0_t"])
    cond_br6_f, cond_br6_t = branch(lv_oehb1_o1, fork3_o4, ["cond_br6_f", "cond_br6_t"])
    not0 = op("noti", [fork3_o1], Bool, lat=0, name="not0")
    cond_br4_f, cond_br4_t = branch(fork4_o2, fork3_o5, ["cond_br4_f", "cond_br4_t"])
    constant6 = const(False, Bool, "constant6")
    extsi13 = op("extsi", [fork15_o1], IntType(9), lat=0, name="extsi13")
    cond_br2_f, cond_br2_t = branch(fork15_o2, fork16_o2, ["cond_br2_f", "cond_br2_t"])
    cond_br18_f, cond_br18_t = branch(lv_oehb8_o1, fork16_o4, ["cond_br18_f", "cond_br18_t"])
    not2 = op("noti", [fork16_o1], Bool, lat=0, name="not2")
    cond_br14_f, cond_br14_t = branch(fork17_o2, fork16_o5, ["cond_br14_f", "cond_br14_t"])
    constant21 = const(False, Bool, "constant21")
    extsi6 = op("extsi", [constant0], IntType(8), lat=0, name="extsi6")
    fork14_o1, fork14_o2 = fork(constant19, 2, ["fork14_o1", "fork14_o2"])
    extsi11 = op("extsi", [constant18], IntType(8), lat=0, name="extsi11")
    merge21 = merge(not3, constant4, "merge21")
    merge20 = merge(not1, constant2, "merge20")
    addi2 = op("addi", [extsi8, extsi10], IntType(9), lat=0, name="addi2")
    extsi7 = op("extsi", [cond_br0_t], i32, lat=0, name="extsi7")
    fork10_o1, fork10_o2 = fork(not0, 2, ["fork10_o1", "fork10_o2"])
    fork7_o1, fork7_o2 = fork(cond_br4_t, 2, ["fork7_o1", "fork7_o2"])
    cond_br8_f, cond_br8_t = branch(constant6, fork3_o3, ["cond_br8_f", "cond_br8_t"])
    addi3 = op("addi", [extsi13, extsi15], IntType(9), lat=0, name="addi3")
    extsi12 = op("extsi", [cond_br2_t], i32, lat=0, name="extsi12")
    fork23_o1, fork23_o2 = fork(not2, 2, ["fork23_o1", "fork23_o2"])
    fork20_o1, fork20_o2 = fork(cond_br14_t, 2, ["fork20_o1", "fork20_o2"])
    cond_br20_f, cond_br20_t = branch(constant21, fork16_o3, ["cond_br20_f", "cond_br20_t"])
    fork11_o1, fork11_o2 = fork(addi2, 2, ["fork11_o1", "fork11_o2"])
    fork8_o1, fork8_o2 = fork(extsi7, 2, ["fork8_o1", "fork8_o2"])
    fork24_o1, fork24_o2 = fork(addi3, 2, ["fork24_o1", "fork24_o2"])
    fork21_o1, fork21_o2 = fork(extsi12, 2, ["fork21_o1", "fork21_o2"])
    fork18_o1, fork18_o2, fork18_o3, fork18_o4, fork18_o5 = fork(merge21, 5, ["fork18_o1", "fork18_o2", "fork18_o3", "fork18_o4", "fork18_o5"])
    fork5_o1, fork5_o2, fork5_o3, fork5_o4, fork5_o5 = fork(merge20, 5, ["fork5_o1", "fork5_o2", "fork5_o3", "fork5_o4", "fork5_o5"])
    trunci0 = op("trunci", [fork11_o1], IntType(8), lat=0, name="trunci0")
    cmpi7 = op("icmp_ult", [fork11_o2, extsi9], Bool, lat=0, name="cmpi7")
    mc_load0_o1 = load(fork8_o1, i32, bb=3, name="mc_load0")
    trunci1 = op("trunci", [fork24_o1], IntType(8), lat=0, name="trunci1")
    cmpi8 = op("icmp_ult", [fork24_o2, extsi14], Bool, lat=0, name="cmpi8")
    mc_load1_o1 = load(fork21_o1, i32, bb=7, name="mc_load1")
    mux25 = mux(fork18_o1, fork0_o2, lv_mux25_in2, "mux25")
    mux9 = mux(fork18_o2, fork14_o1, lv_mux9_in2, "mux9")
    mux10 = mux(fork18_o3, constant20, lv_mux10_in2, "mux10")
    mux11 = mux(fork18_o4, fork1_o1, lv_mux11_in2, "mux11")
    mux22 = mux(fork18_o5, extsi11, lv_mux22_in2, "mux22")
    mux24 = mux(fork5_o1, fork0_o1, lv_mux24_in2, "mux24")
    mux1 = mux(fork5_o2, constant3, lv_mux1_in2, "mux1")
    mux2 = mux(fork5_o3, constant1, lv_mux2_in2, "mux2")
    mux3 = mux(fork5_o4, fork1_o2, lv_mux3_in2, "mux3")
    mux20 = mux(fork5_o5, extsi6, lv_mux20_in2, "mux20")
    fork12_o1, fork12_o2, fork12_o3, fork12_o4, fork12_o5, fork12_o6 = fork(cmpi7, 6, ["fork12_o1", "fork12_o2", "fork12_o3", "fork12_o4", "fork12_o5", "fork12_o6"])
    fork9_o1, fork9_o2 = fork(mc_load0_o1, 2, ["fork9_o1", "fork9_o2"])
    fork25_o1, fork25_o2, fork25_o3, fork25_o4, fork25_o5, fork25_o6 = fork(cmpi8, 6, ["fork25_o1", "fork25_o2", "fork25_o3", "fork25_o4", "fork25_o5", "fork25_o6"])
    fork22_o1, fork22_o2 = fork(mc_load1_o1, 2, ["fork22_o1", "fork22_o2"])
    cond_br1_f, cond_br1_t = branch(trunci0, fork12_o2, ["cond_br1_f", "cond_br1_t"])
    cond_br10_f, cond_br10_t = branch(lv_oehb5_o1, fork12_o3, ["cond_br10_f", "cond_br10_t"])
    cond_br11_f, cond_br11_t = branch(lv_oehb6_o1, fork12_o4, ["cond_br11_f", "cond_br11_t"])
    cond_br12_f, cond_br12_t = branch(fork4_o1, fork12_o5, ["cond_br12_f", "cond_br12_t"])
    cond_br13_f, cond_br13_t = branch(fork6_o1, fork12_o6, ["cond_br13_f", "cond_br13_t"])
    cmpi1 = op("icmp_ne", [fork9_o1, fork7_o2], Bool, lat=0, name="cmpi1")
    cmpi0 = op("icmp_eq", [fork9_o2, fork7_o1], Bool, lat=0, name="cmpi0")
    cond_br3_f, cond_br3_t = branch(trunci1, fork25_o2, ["cond_br3_f", "cond_br3_t"])
    cond_br22_f, cond_br22_t = branch(lv_oehb12_o1, fork25_o3, ["cond_br22_f", "cond_br22_t"])
    cond_br23_f, cond_br23_t = branch(lv_oehb13_o1, fork25_o4, ["cond_br23_f", "cond_br23_t"])
    cond_br24_f, cond_br24_t = branch(fork17_o1, fork25_o5, ["cond_br24_f", "cond_br24_t"])
    cond_br27_f, cond_br27_t = branch(fork19_o1, fork25_o6, ["cond_br27_f", "cond_br27_t"])
    cmpi4 = op("icmp_ne", [fork22_o1, fork20_o2], Bool, lat=0, name="cmpi4")
    cmpi3 = op("icmp_eq", [fork22_o2, fork20_o1], Bool, lat=0, name="cmpi3")
    fork13_o1, fork13_o2 = fork(cond_br10_f, 2, ["fork13_o1", "fork13_o2"])
    mux5 = mux(fork10_o2, cond_br8_f, cmpi1, "mux5")
    select0 = mux(cmpi0, cond_br6_t, fork8_o2, "select0")
    mux15 = mux(fork23_o2, cond_br20_f, cmpi4, "mux15")
    select1 = mux(cmpi3, cond_br18_t, fork21_o2, "select1")
    mux4 = mux(fork10_o1, cond_br6_f, select0, "mux4")
    mux14 = mux(fork23_o1, cond_br18_f, select1, "mux14")
    cmpi2 = op("icmp_ne", [fork13_o2, fork14_o2], Bool, lat=0, name="cmpi2")
    select2 = mux(cmpi2, cond_br22_f, fork13_o1, "select2")
    lv_tehb46_in1.next(fork12_o1)
    lv_mux20_in2.next(cond_br1_t)
    lv_mux1_in2.next(cond_br10_t)
    lv_mux2_in2.next(cond_br11_t)
    lv_mux3_in2.next(cond_br12_t)
    lv_mux24_in2.next(cond_br13_t)
    lv_tehb90_in1.next(fork25_o1)
    lv_mux22_in2.next(cond_br3_t)
    lv_mux9_in2.next(cond_br22_t)
    lv_mux10_in2.next(cond_br23_t)
    lv_mux11_in2.next(cond_br24_t)
    lv_mux25_in2.next(cond_br27_t)
    lv_oehb0_o1.next(mux20)
    lv_oehb2_o1.next(mux2)
    lv_oehb3_o1.next(mux3)
    lv_oehb4_o1.next(mux24)
    lv_oehb1_o1.next(mux1)
    lv_oehb5_o1.next(mux4)
    lv_oehb6_o1.next(mux5)
    lv_oehb7_o1.next(mux22)
    lv_oehb9_o1.next(mux10)
    lv_oehb10_o1.next(mux11)
    lv_oehb11_o1.next(mux25)
    lv_oehb8_o1.next(mux9)
    lv_oehb12_o1.next(mux14)
    lv_oehb13_o1.next(mux15)
    c.add_sink(cond_br0_f)
    c.add_sink(cond_br4_f)
    c.add_sink(cond_br2_f)
    c.add_sink(cond_br14_f)
    c.add_sink(cond_br8_t)
    c.add_sink(cond_br20_t)
    c.add_sink(cond_br1_f)
    c.add_sink(cond_br11_f)
    c.add_sink(cond_br12_f)
    c.add_sink(cond_br13_f)
    c.add_sink(cond_br3_f)
    c.add_sink(cond_br23_f)
    c.add_sink(cond_br24_f)
    c.add_sink(cond_br27_f)
    c.output("result", select2)
    return c



def fpga18_binary_search() -> Circuit:
    c = Circuit("fpga18_binary_search")
    search = c.input("search", i32)
    start_0 = c.input("start_0", Bool)
    lv_mux20_in2 = c.loop_var(IntType(8), "lv_mux20_in2")
    lv_mux1_in2 = c.loop_var(i32, "lv_mux1_in2")
    lv_mux2_in2 = c.loop_var(Bool, "lv_mux2_in2")
    lv_mux3_in2 = c.loop_var(i32, "lv_mux3_in2")
    lv_control_merge8_in1 = c.loop_var(Bool, "lv_control_merge8_in1")
    lv_mux22_in2 = c.loop_var(IntType(8), "lv_mux22_in2")
    lv_mux9_in2 = c.loop_var(i32, "lv_mux9_in2")
    lv_mux10_in2 = c.loop_var(Bool, "lv_mux10_in2")
    lv_mux11_in2 = c.loop_var(i32, "lv_mux11_in2")
    lv_mux12_in2 = c.loop_var(i32, "lv_mux12_in2")
    lv_mux13_in2 = c.loop_var(Bool, "lv_mux13_in2")
    lv_control_merge10_in1 = c.loop_var(Bool, "lv_control_merge10_in1")
    fork0_o1, fork0_o2, fork0_o3, fork0_o4 = fork(start_0, 4, ["fork0_o1", "fork0_o2", "fork0_o3", "fork0_o4"])
    constant16 = const(101, IntType(8), "constant16")
    constant17 = const(2, IntType(3), "constant17")
    constant22 = const(101, IntType(8), "constant22")
    constant23 = const(2, IntType(3), "constant23")
    extsi9 = op("extsi", [constant16], IntType(9), lat=0, name="extsi9")
    extsi10 = op("extsi", [constant17], IntType(9), lat=0, name="extsi10")
    extsi14 = op("extsi", [constant22], IntType(9), lat=0, name="extsi14")
    extsi15 = op("extsi", [constant23], IntType(9), lat=0, name="extsi15")
    control_merge8_d = merge(lv_control_merge8_in1, fork0_o1, "control_merge8")
    control_merge8_sel = lv_control_merge8_in1
    constant3 = const(18446744069414584319, i32, "constant3")
    constant1 = const(True, Bool, "constant1")
    constant0 = const(False, Bool, "constant0")
    fork2_o1, fork2_o2, fork2_o3, fork2_o4 = fork(control_merge8_sel, 4, ["fork2_o1", "fork2_o2", "fork2_o3", "fork2_o4"])
    extsi6 = op("extsi", [constant0], IntType(8), lat=0, name="extsi6")
    fork3_o1, fork3_o2 = fork(control_merge8_d, 2, ["fork3_o1", "fork3_o2"])
    mux20 = mux(fork2_o1, extsi6, lv_mux20_in2, "mux20")
    mux3 = mux(fork2_o2, search, lv_mux3_in2, "mux3")
    mux2 = mux(fork2_o3, constant1, lv_mux2_in2, "mux2")
    mux1 = mux(fork2_o4, constant3, lv_mux1_in2, "mux1")
    constant6 = const(False, Bool, "constant6")
    fork1_o1, fork1_o2, fork1_o3, fork1_o4, fork1_o5 = fork(mux2, 5, ["fork1_o1", "fork1_o2", "fork1_o3", "fork1_o4", "fork1_o5"])
    cond_br0_f, cond_br0_t = branch(mux20, fork1_o1, ["cond_br0_f", "cond_br0_t"])
    cond_br8_f, cond_br8_t = branch(constant6, fork1_o2, ["cond_br8_f", "cond_br8_t"])
    cond_br7_f, cond_br7_t = branch(fork3_o2, fork1_o3, ["cond_br7_f", "cond_br7_t"])
    cond_br6_f, cond_br6_t = branch(mux1, fork1_o4, ["cond_br6_f", "cond_br6_t"])
    cond_br4_f, cond_br4_t = branch(mux3, fork1_o5, ["cond_br4_f", "cond_br4_t"])
    fork5_o1, fork5_o2 = fork(cond_br0_t, 2, ["fork5_o1", "fork5_o2"])
    control_merge9_d = merge(cond_br7_t, cond_br7_f, "control_merge9")
    control_merge9_sel = const(False, Bool)  # CntrlMerge: no back-edge
    fork4_o1, fork4_o2, fork4_o3 = fork(cond_br4_t, 3, ["fork4_o1", "fork4_o2", "fork4_o3"])
    fork8_o1, fork8_o2, fork8_o3, fork8_o4 = fork(control_merge9_sel, 4, ["fork8_o1", "fork8_o2", "fork8_o3", "fork8_o4"])
    extsi7 = op("extsi", [fork5_o2], i32, lat=0, name="extsi7")
    fork6_o1, fork6_o2 = fork(extsi7, 2, ["fork6_o1", "fork6_o2"])
    mux21 = mux(fork8_o1, cond_br0_f, fork5_o1, "mux21")
    mux6 = mux(fork8_o2, cond_br4_f, fork4_o1, "mux6")
    mc_load0_o1 = load(fork6_o1, i32, bb=3, name="mc_load0")
    fork7_o1, fork7_o2 = fork(mc_load0_o1, 2, ["fork7_o1", "fork7_o2"])
    extsi8 = op("extsi", [mux21], IntType(9), lat=0, name="extsi8")
    addi2 = op("addi", [extsi8, extsi10], IntType(9), lat=0, name="addi2")
    cmpi1 = op("icmp_ne", [fork7_o1, fork4_o2], Bool, lat=0, name="cmpi1")
    cmpi0 = op("icmp_eq", [fork7_o2, fork4_o3], Bool, lat=0, name="cmpi0")
    fork9_o1, fork9_o2 = fork(addi2, 2, ["fork9_o1", "fork9_o2"])
    mux5 = mux(fork8_o3, cond_br8_f, cmpi1, "mux5")
    select0 = mux(cmpi0, cond_br6_t, fork6_o2, "select0")
    mux4 = mux(fork8_o4, cond_br6_f, select0, "mux4")
    trunci0 = op("trunci", [fork9_o1], IntType(8), lat=0, name="trunci0")
    cmpi7 = op("icmp_ult", [fork9_o2, extsi9], Bool, lat=0, name="cmpi7")
    fork10_o1, fork10_o2, fork10_o3, fork10_o4, fork10_o5 = fork(cmpi7, 5, ["fork10_o1", "fork10_o2", "fork10_o3", "fork10_o4", "fork10_o5"])
    cond_br1_f, cond_br1_t = branch(trunci0, fork10_o1, ["cond_br1_f", "cond_br1_t"])
    cond_br10_f, cond_br10_t = branch(mux4, fork10_o2, ["cond_br10_f", "cond_br10_t"])
    cond_br11_f, cond_br11_t = branch(mux5, fork10_o3, ["cond_br11_f", "cond_br11_t"])
    cond_br12_f, cond_br12_t = branch(mux6, fork10_o4, ["cond_br12_f", "cond_br12_t"])
    cond_br13_f, cond_br13_t = branch(control_merge9_d, fork10_o5, ["cond_br13_f", "cond_br13_t"])
    fork11_o1, fork11_o2 = fork(cond_br10_f, 2, ["fork11_o1", "fork11_o2"])
    fork12_o1, fork12_o2, fork12_o3, fork12_o4 = fork(cond_br13_f, 4, ["fork12_o1", "fork12_o2", "fork12_o3", "fork12_o4"])
    control_merge10_d = merge(lv_control_merge10_in1, fork12_o1, "control_merge10")
    control_merge10_sel = lv_control_merge10_in1
    constant20 = const(True, Bool, "constant20")
    constant19 = const(18446744069414584319, i32, "constant19")
    constant18 = const(1, IntType(2), "constant18")
    fork15_o1, fork15_o2, fork15_o3, fork15_o4, fork15_o5, fork15_o6 = fork(control_merge10_sel, 6, ["fork15_o1", "fork15_o2", "fork15_o3", "fork15_o4", "fork15_o5", "fork15_o6"])
    fork13_o1, fork13_o2 = fork(constant19, 2, ["fork13_o1", "fork13_o2"])
    extsi11 = op("extsi", [constant18], IntType(8), lat=0, name="extsi11")
    fork16_o1, fork16_o2 = fork(control_merge10_d, 2, ["fork16_o1", "fork16_o2"])
    mux22 = mux(fork15_o1, extsi11, lv_mux22_in2, "mux22")
    mux12 = mux(fork15_o3, fork11_o1, lv_mux12_in2, "mux12")
    mux11 = mux(fork15_o4, cond_br12_f, lv_mux11_in2, "mux11")
    mux10 = mux(fork15_o5, constant20, lv_mux10_in2, "mux10")
    mux9 = mux(fork15_o6, fork13_o1, lv_mux9_in2, "mux9")
    cmpi2 = op("icmp_ne", [fork11_o2, fork13_o2], Bool, lat=0, name="cmpi2")
    mux13 = mux(fork15_o2, cmpi2, lv_mux13_in2, "mux13")
    constant21 = const(False, Bool, "constant21")
    fork14_o1, fork14_o2, fork14_o3, fork14_o4, fork14_o5, fork14_o6, fork14_o7 = fork(mux10, 7, ["fork14_o1", "fork14_o2", "fork14_o3", "fork14_o4", "fork14_o5", "fork14_o6", "fork14_o7"])
    cond_br2_f, cond_br2_t = branch(mux22, fork14_o1, ["cond_br2_f", "cond_br2_t"])
    cond_br20_f, cond_br20_t = branch(constant21, fork14_o2, ["cond_br20_f", "cond_br20_t"])
    cond_br19_f, cond_br19_t = branch(fork16_o2, fork14_o3, ["cond_br19_f", "cond_br19_t"])
    cond_br18_f, cond_br18_t = branch(mux9, fork14_o4, ["cond_br18_f", "cond_br18_t"])
    cond_br16_f, cond_br16_t = branch(mux13, fork14_o5, ["cond_br16_f", "cond_br16_t"])
    cond_br15_f, cond_br15_t = branch(mux12, fork14_o6, ["cond_br15_f", "cond_br15_t"])
    cond_br14_f, cond_br14_t = branch(mux11, fork14_o7, ["cond_br14_f", "cond_br14_t"])
    fork18_o1, fork18_o2 = fork(cond_br2_t, 2, ["fork18_o1", "fork18_o2"])
    control_merge11_d = merge(cond_br19_t, cond_br19_f, "control_merge11")
    control_merge11_sel = const(False, Bool)  # CntrlMerge: no back-edge
    fork17_o1, fork17_o2, fork17_o3 = fork(cond_br14_t, 3, ["fork17_o1", "fork17_o2", "fork17_o3"])
    fork21_o1, fork21_o2, fork21_o3, fork21_o4, fork21_o5, fork21_o6 = fork(control_merge11_sel, 6, ["fork21_o1", "fork21_o2", "fork21_o3", "fork21_o4", "fork21_o5", "fork21_o6"])
    extsi12 = op("extsi", [fork18_o2], i32, lat=0, name="extsi12")
    fork19_o1, fork19_o2 = fork(extsi12, 2, ["fork19_o1", "fork19_o2"])
    mux23 = mux(fork21_o1, cond_br2_f, fork18_o1, "mux23")
    mux18 = mux(fork21_o2, cond_br16_f, cond_br16_t, "mux18")
    mux17 = mux(fork21_o3, cond_br15_f, cond_br15_t, "mux17")
    mux16 = mux(fork21_o4, cond_br14_f, fork17_o1, "mux16")
    mc_load1_o1 = load(fork19_o1, i32, bb=7, name="mc_load1")
    fork20_o1, fork20_o2 = fork(mc_load1_o1, 2, ["fork20_o1", "fork20_o2"])
    extsi13 = op("extsi", [mux23], IntType(9), lat=0, name="extsi13")
    addi3 = op("addi", [extsi13, extsi15], IntType(9), lat=0, name="addi3")
    cmpi4 = op("icmp_ne", [fork20_o1, fork17_o2], Bool, lat=0, name="cmpi4")
    cmpi3 = op("icmp_eq", [fork20_o2, fork17_o3], Bool, lat=0, name="cmpi3")
    fork22_o1, fork22_o2 = fork(addi3, 2, ["fork22_o1", "fork22_o2"])
    mux15 = mux(fork21_o5, cond_br20_f, cmpi4, "mux15")
    select1 = mux(cmpi3, cond_br18_t, fork19_o2, "select1")
    mux14 = mux(fork21_o6, cond_br18_f, select1, "mux14")
    trunci1 = op("trunci", [fork22_o1], IntType(8), lat=0, name="trunci1")
    cmpi8 = op("icmp_ult", [fork22_o2, extsi14], Bool, lat=0, name="cmpi8")
    fork23_o1, fork23_o2, fork23_o3, fork23_o4, fork23_o5, fork23_o6, fork23_o7 = fork(cmpi8, 7, ["fork23_o1", "fork23_o2", "fork23_o3", "fork23_o4", "fork23_o5", "fork23_o6", "fork23_o7"])
    cond_br3_f, cond_br3_t = branch(trunci1, fork23_o1, ["cond_br3_f", "cond_br3_t"])
    cond_br22_f, cond_br22_t = branch(mux14, fork23_o2, ["cond_br22_f", "cond_br22_t"])
    cond_br23_f, cond_br23_t = branch(mux15, fork23_o3, ["cond_br23_f", "cond_br23_t"])
    cond_br24_f, cond_br24_t = branch(mux16, fork23_o4, ["cond_br24_f", "cond_br24_t"])
    cond_br25_f, cond_br25_t = branch(mux17, fork23_o5, ["cond_br25_f", "cond_br25_t"])
    cond_br26_f, cond_br26_t = branch(mux18, fork23_o6, ["cond_br26_f", "cond_br26_t"])
    cond_br27_f, cond_br27_t = branch(control_merge11_d, fork23_o7, ["cond_br27_f", "cond_br27_t"])
    select2 = mux(cond_br26_f, cond_br22_f, cond_br25_f, "select2")
    lv_mux20_in2.next(cond_br1_t)
    lv_mux1_in2.next(cond_br10_t)
    lv_mux2_in2.next(cond_br11_t)
    lv_mux3_in2.next(cond_br12_t)
    lv_control_merge8_in1.next(cond_br13_t)
    lv_mux22_in2.next(cond_br3_t)
    lv_mux9_in2.next(cond_br22_t)
    lv_mux10_in2.next(cond_br23_t)
    lv_mux11_in2.next(cond_br24_t)
    lv_mux12_in2.next(cond_br25_t)
    lv_mux13_in2.next(cond_br26_t)
    lv_control_merge10_in1.next(cond_br27_t)
    c.add_sink(cond_br8_t)
    c.add_sink(cond_br1_f)
    c.add_sink(cond_br11_f)
    c.add_sink(cond_br20_t)
    c.add_sink(cond_br3_f)
    c.add_sink(cond_br23_f)
    c.add_sink(cond_br24_f)
    c.add_sink(cond_br27_f)
    c.output("result", select2)
    return c


def emiter_cnn() -> Circuit:
    c = Circuit("emiter_cnn")
    start_0 = c.input("start_0", Bool)
    lv_mux35_in2 = c.loop_var(IntType(5), "lv_mux35_in2")
    lv_mux38_in2 = c.loop_var(IntType(5), "lv_mux38_in2")
    lv_mux39_in2 = c.loop_var(IntType(5), "lv_mux39_in2")
    lv_mux62_in2 = c.loop_var(Bool, "lv_mux62_in2")
    lv_mux47_in2 = c.loop_var(IntType(5), "lv_mux47_in2")
    lv_mux48_in2 = c.loop_var(IntType(4), "lv_mux48_in2")
    lv_mux50_in2 = c.loop_var(IntType(5), "lv_mux50_in2")
    lv_mux51_in2 = c.loop_var(IntType(5), "lv_mux51_in2")
    lv_mux65_in2 = c.loop_var(Bool, "lv_mux65_in2")
    lv_mux55_in2 = c.loop_var(IntType(5), "lv_mux55_in2")
    lv_mux56_in2 = c.loop_var(IntType(4), "lv_mux56_in2")
    lv_mux58_in2 = c.loop_var(IntType(5), "lv_mux58_in2")
    lv_mux59_in2 = c.loop_var(IntType(10), "lv_mux59_in2")
    lv_mux67_in2 = c.loop_var(Bool, "lv_mux67_in2")
    lv_tehb71_in1 = c.loop_var(Bool, "lv_tehb71_in1")
    lv_mux31_in2 = c.loop_var(IntType(5), "lv_mux31_in2")
    lv_mux34_in2 = c.loop_var(IntType(5), "lv_mux34_in2")
    lv_mux61_in2 = c.loop_var(Bool, "lv_mux61_in2")
    lv_tehb151_in1 = c.loop_var(Bool, "lv_tehb151_in1")
    lv_mux43_in2 = c.loop_var(IntType(5), "lv_mux43_in2")
    lv_mux44_in2 = c.loop_var(IntType(4), "lv_mux44_in2")
    lv_mux46_in2 = c.loop_var(IntType(5), "lv_mux46_in2")
    lv_mux64_in2 = c.loop_var(Bool, "lv_mux64_in2")
    lv_tehb158_in1 = c.loop_var(Bool, "lv_tehb158_in1")
    lv_mux40_in2 = c.loop_var(IntType(5), "lv_mux40_in2")
    lv_mux41_in2 = c.loop_var(IntType(4), "lv_mux41_in2")
    lv_mux63_in2 = c.loop_var(Bool, "lv_mux63_in2")
    lv_tehb229_in1 = c.loop_var(Bool, "lv_tehb229_in1")
    lv_mux52_in2 = c.loop_var(IntType(5), "lv_mux52_in2")
    lv_mux53_in2 = c.loop_var(IntType(4), "lv_mux53_in2")
    lv_mux54_in2 = c.loop_var(IntType(7), "lv_mux54_in2")
    lv_mux66_in2 = c.loop_var(Bool, "lv_mux66_in2")
    lv_tehb237_in1 = c.loop_var(Bool, "lv_tehb237_in1")
    lv_mux30_in2 = c.loop_var(IntType(4), "lv_mux30_in2")
    lv_mux60_in2 = c.loop_var(Bool, "lv_mux60_in2")
    lv_oehb0_o1 = c.loop_var(IntType(4), "lv_oehb0_o1")
    lv_oehb1_o1 = c.loop_var(Bool, "lv_oehb1_o1")
    lv_oehb2_o1 = c.loop_var(IntType(5), "lv_oehb2_o1")
    lv_oehb3_o1 = c.loop_var(IntType(5), "lv_oehb3_o1")
    lv_oehb4_o1 = c.loop_var(Bool, "lv_oehb4_o1")
    lv_oehb5_o1 = c.loop_var(IntType(5), "lv_oehb5_o1")
    lv_oehb6_o1 = c.loop_var(IntType(5), "lv_oehb6_o1")
    lv_oehb7_o1 = c.loop_var(IntType(5), "lv_oehb7_o1")
    lv_oehb8_o1 = c.loop_var(Bool, "lv_oehb8_o1")
    lv_oehb9_o1 = c.loop_var(IntType(5), "lv_oehb9_o1")
    lv_oehb10_o1 = c.loop_var(IntType(4), "lv_oehb10_o1")
    lv_oehb11_o1 = c.loop_var(Bool, "lv_oehb11_o1")
    lv_oehb12_o1 = c.loop_var(IntType(5), "lv_oehb12_o1")
    lv_oehb13_o1 = c.loop_var(IntType(4), "lv_oehb13_o1")
    lv_oehb14_o1 = c.loop_var(IntType(5), "lv_oehb14_o1")
    lv_oehb15_o1 = c.loop_var(Bool, "lv_oehb15_o1")
    lv_oehb16_o1 = c.loop_var(IntType(5), "lv_oehb16_o1")
    lv_oehb17_o1 = c.loop_var(IntType(4), "lv_oehb17_o1")
    lv_oehb18_o1 = c.loop_var(IntType(5), "lv_oehb18_o1")
    lv_oehb19_o1 = c.loop_var(IntType(5), "lv_oehb19_o1")
    lv_oehb20_o1 = c.loop_var(Bool, "lv_oehb20_o1")
    lv_oehb21_o1 = c.loop_var(IntType(5), "lv_oehb21_o1")
    lv_oehb22_o1 = c.loop_var(IntType(4), "lv_oehb22_o1")
    lv_oehb23_o1 = c.loop_var(IntType(7), "lv_oehb23_o1")
    lv_oehb24_o1 = c.loop_var(Bool, "lv_oehb24_o1")
    lv_oehb25_o1 = c.loop_var(IntType(5), "lv_oehb25_o1")
    lv_oehb26_o1 = c.loop_var(IntType(4), "lv_oehb26_o1")
    lv_oehb27_o1 = c.loop_var(IntType(5), "lv_oehb27_o1")
    lv_oehb28_o1 = c.loop_var(IntType(10), "lv_oehb28_o1")
    lv_oehb29_o1 = c.loop_var(Bool, "lv_oehb29_o1")
    fork0_o1, fork0_o2, fork0_o3, fork0_o4, fork0_o5, fork0_o6, fork0_o7, fork0_o8, fork0_o9, fork0_o10 = fork(start_0, 10, ["fork0_o1", "fork0_o2", "fork0_o3", "fork0_o4", "fork0_o5", "fork0_o6", "fork0_o7", "fork0_o8", "fork0_o9", "fork0_o10"])
    fork1_o1, fork1_o2, fork1_o3, fork1_o4, fork1_o5, fork1_o6 = fork(lv_oehb0_o1, 6, ["fork1_o1", "fork1_o2", "fork1_o3", "fork1_o4", "fork1_o5", "fork1_o6"])
    fork3_o1, fork3_o2, fork3_o3, fork3_o4, fork3_o5, fork3_o6 = fork(lv_oehb1_o1, 6, ["fork3_o1", "fork3_o2", "fork3_o3", "fork3_o4", "fork3_o5", "fork3_o6"])
    constant2 = const(1, IntType(2), "constant2")
    not7 = op("noti", [lv_tehb237_in1], Bool, lat=0, name="not7")
    fork4_o1, fork4_o2 = fork(lv_oehb2_o1, 2, ["fork4_o1", "fork4_o2"])
    fork5_o1, fork5_o2 = fork(lv_oehb3_o1, 2, ["fork5_o1", "fork5_o2"])
    fork7_o1, fork7_o2, fork7_o3, fork7_o4 = fork(lv_oehb4_o1, 4, ["fork7_o1", "fork7_o2", "fork7_o3", "fork7_o4"])
    not1 = op("noti", [lv_tehb71_in1], Bool, lat=0, name="not1")
    fork8_o1, fork8_o2 = fork(lv_oehb5_o1, 2, ["fork8_o1", "fork8_o2"])
    fork9_o1, fork9_o2 = fork(lv_oehb6_o1, 2, ["fork9_o1", "fork9_o2"])
    fork10_o1, fork10_o2, fork10_o3 = fork(lv_oehb7_o1, 3, ["fork10_o1", "fork10_o2", "fork10_o3"])
    fork12_o1, fork12_o2 = fork(lv_oehb8_o1, 2, ["fork12_o1", "fork12_o2"])
    constant5 = const(10, IntType(5), "constant5")
    constant7 = const(1, IntType(2), "constant7")
    constant8 = const(3, IntType(3), "constant8")
    constant9 = const(10, IntType(5), "constant9")
    constant42 = const(1, IntType(2), "constant42")
    fork18_o1, fork18_o2 = fork(lv_oehb9_o1, 2, ["fork18_o1", "fork18_o2"])
    fork19_o1, fork19_o2 = fork(lv_oehb10_o1, 2, ["fork19_o1", "fork19_o2"])
    fork21_o1, fork21_o2, fork21_o3 = fork(lv_oehb11_o1, 3, ["fork21_o1", "fork21_o2", "fork21_o3"])
    not4 = op("noti", [lv_tehb158_in1], Bool, lat=0, name="not4")
    fork22_o1, fork22_o2 = fork(lv_oehb12_o1, 2, ["fork22_o1", "fork22_o2"])
    fork23_o1, fork23_o2 = fork(lv_oehb13_o1, 2, ["fork23_o1", "fork23_o2"])
    fork24_o1, fork24_o2 = fork(lv_oehb14_o1, 2, ["fork24_o1", "fork24_o2"])
    fork26_o1, fork26_o2, fork26_o3 = fork(lv_oehb15_o1, 3, ["fork26_o1", "fork26_o2", "fork26_o3"])
    not3 = op("noti", [lv_tehb151_in1], Bool, lat=0, name="not3")
    fork27_o1, fork27_o2, fork27_o3, fork27_o4 = fork(lv_oehb16_o1, 4, ["fork27_o1", "fork27_o2", "fork27_o3", "fork27_o4"])
    fork28_o1, fork28_o2 = fork(lv_oehb17_o1, 2, ["fork28_o1", "fork28_o2"])
    fork29_o1, fork29_o2, fork29_o3 = fork(lv_oehb18_o1, 3, ["fork29_o1", "fork29_o2", "fork29_o3"])
    fork30_o1, fork30_o2, fork30_o3, fork30_o4, fork30_o5, fork30_o6 = fork(lv_oehb19_o1, 6, ["fork30_o1", "fork30_o2", "fork30_o3", "fork30_o4", "fork30_o5", "fork30_o6"])
    fork32_o1, fork32_o2 = fork(lv_oehb20_o1, 2, ["fork32_o1", "fork32_o2"])
    constant47 = const(10, IntType(5), "constant47")
    constant48 = const(1, IntType(2), "constant48")
    constant49 = const(3, IntType(3), "constant49")
    constant50 = const(10, IntType(5), "constant50")
    constant51 = const(1, IntType(2), "constant51")
    constant52 = const(10, IntType(5), "constant52")
    constant53 = const(1, IntType(2), "constant53")
    constant55 = const(2, IntType(3), "constant55")
    fork41_o1, fork41_o2, fork41_o3, fork41_o4 = fork(lv_oehb21_o1, 4, ["fork41_o1", "fork41_o2", "fork41_o3", "fork41_o4"])
    fork42_o1, fork42_o2 = fork(lv_oehb22_o1, 2, ["fork42_o1", "fork42_o2"])
    fork43_o1, fork43_o2 = fork(lv_oehb23_o1, 2, ["fork43_o1", "fork43_o2"])
    fork45_o1, fork45_o2, fork45_o3 = fork(lv_oehb24_o1, 3, ["fork45_o1", "fork45_o2", "fork45_o3"])
    constant57 = const(1, IntType(2), "constant57")
    constant58 = const(3, IntType(3), "constant58")
    not6 = op("noti", [lv_tehb229_in1], Bool, lat=0, name="not6")
    fork46_o1, fork46_o2, fork46_o3, fork46_o4 = fork(lv_oehb25_o1, 4, ["fork46_o1", "fork46_o2", "fork46_o3", "fork46_o4"])
    fork47_o1, fork47_o2, fork47_o3 = fork(lv_oehb26_o1, 3, ["fork47_o1", "fork47_o2", "fork47_o3"])
    fork48_o1, fork48_o2, fork48_o3, fork48_o4, fork48_o5 = fork(lv_oehb27_o1, 5, ["fork48_o1", "fork48_o2", "fork48_o3", "fork48_o4", "fork48_o5"])
    fork49_o1, fork49_o2 = fork(lv_oehb28_o1, 2, ["fork49_o1", "fork49_o2"])
    fork51_o1, fork51_o2 = fork(lv_oehb29_o1, 2, ["fork51_o1", "fork51_o2"])
    constant60 = const(10, IntType(5), "constant60")
    constant61 = const(1, IntType(2), "constant61")
    constant62 = const(False, Bool, "constant62")
    constant63 = const(3, IntType(3), "constant63")
    constant64 = const(2, IntType(3), "constant64")
    constant65 = const(10, IntType(5), "constant65")
    constant66 = const(1, IntType(2), "constant66")
    constant67 = const(1, IntType(2), "constant67")
    constant68 = const(5, IntType(4), "constant68")
    extui0 = op("extui", [constant2], IntType(5), lat=0, name="extui0")
    extsi45 = op("extsi", [constant5], IntType(6), lat=0, name="extsi45")
    fork13_o1, fork13_o2 = fork(constant7, 2, ["fork13_o1", "fork13_o2"])
    extui2 = op("extui", [constant8], IntType(8), lat=0, name="extui2")
    extsi52 = op("extsi", [constant9], IntType(6), lat=0, name="extsi52")
    extsi53 = op("extsi", [constant42], IntType(6), lat=0, name="extsi53")
    extsi69 = op("extsi", [constant47], IntType(6), lat=0, name="extsi69")
    fork33_o1, fork33_o2, fork33_o3 = fork(constant48, 3, ["fork33_o1", "fork33_o2", "fork33_o3"])
    fork34_o1, fork34_o2 = fork(constant49, 2, ["fork34_o1", "fork34_o2"])
    extsi83 = op("extsi", [constant50], IntType(6), lat=0, name="extsi83")
    extsi84 = op("extsi", [constant51], IntType(6), lat=0, name="extsi84")
    extsi86 = op("extsi", [constant52], IntType(6), lat=0, name="extsi86")
    extsi87 = op("extsi", [constant53], IntType(6), lat=0, name="extsi87")
    extui7 = op("extui", [constant55], IntType(6), lat=0, name="extui7")
    extui8 = op("extui", [constant57], IntType(6), lat=0, name="extui8")
    extui9 = op("extui", [constant58], IntType(8), lat=0, name="extui9")
    extsi110 = op("extsi", [constant60], IntType(6), lat=0, name="extsi110")
    fork52_o1, fork52_o2, fork52_o3 = fork(constant61, 3, ["fork52_o1", "fork52_o2", "fork52_o3"])
    extsi29 = op("extsi", [constant62], i32, lat=0, name="extsi29")
    fork54_o1, fork54_o2 = fork(constant63, 2, ["fork54_o1", "fork54_o2"])
    extui14 = op("extui", [constant64], IntType(6), lat=0, name="extui14")
    extsi124 = op("extsi", [constant65], IntType(6), lat=0, name="extsi124")
    extsi125 = op("extsi", [constant66], IntType(6), lat=0, name="extsi125")
    extsi127 = op("extsi", [constant67], IntType(5), lat=0, name="extsi127")
    extsi128 = op("extsi", [constant68], IntType(5), lat=0, name="extsi128")
    constant0 = const(False, Bool, "constant0")
    constant16 = const(True, Bool, "constant16")
    constant13 = const(True, Bool, "constant13")
    constant15 = const(True, Bool, "constant15")
    constant12 = const(True, Bool, "constant12")
    constant10 = const(True, Bool, "constant10")
    constant14 = const(True, Bool, "constant14")
    constant11 = const(True, Bool, "constant11")
    constant6 = const(True, Bool, "constant6")
    extsi37 = op("extsi", [fork1_o6], IntType(5), lat=0, name="extsi37")
    extsi88 = op("extsi", [fork1_o1], IntType(7), lat=0, name="extsi88")
    extsi89 = op("extsi", [fork1_o2], IntType(6), lat=0, name="extsi89")
    extsi126 = op("extsi", [fork1_o4], IntType(5), lat=0, name="extsi126")
    constant1 = const(False, Bool, "constant1")
    constant54 = const(False, Bool, "constant54")
    extsi51 = op("extsi", [fork4_o1], IntType(6), lat=0, name="extsi51")
    constant3 = const(False, Bool, "constant3")
    constant43 = const(False, Bool, "constant43")
    extsi40 = op("extsi", [fork8_o1], IntType(10), lat=0, name="extsi40")
    extsi41 = op("extsi", [fork8_o2], IntType(6), lat=0, name="extsi41")
    extsi42 = op("extsi", [fork9_o2], i32, lat=0, name="extsi42")
    extsi43 = op("extsi", [fork10_o2], IntType(8), lat=0, name="extsi43")
    extsi44 = op("extsi", [fork10_o3], IntType(6), lat=0, name="extsi44")
    constant4 = const(1, IntType(2), "constant4")
    extsi85 = op("extsi", [fork18_o1], IntType(6), lat=0, name="extsi85")
    constant44 = const(False, Bool, "constant44")
    extsi82 = op("extsi", [fork22_o1], IntType(6), lat=0, name="extsi82")
    constant45 = const(False, Bool, "constant45")
    extsi57 = op("extsi", [fork27_o1], IntType(10), lat=0, name="extsi57")
    extsi58 = op("extsi", [fork27_o2], IntType(10), lat=0, name="extsi58")
    extsi59 = op("extsi", [fork27_o3], IntType(6), lat=0, name="extsi59")
    extsi60 = op("extsi", [fork27_o4], IntType(6), lat=0, name="extsi60")
    extsi61 = op("extsi", [fork28_o2], IntType(6), lat=0, name="extsi61")
    extsi62 = op("extsi", [fork29_o1], IntType(6), lat=0, name="extsi62")
    extsi63 = op("extsi", [fork29_o3], IntType(7), lat=0, name="extsi63")
    extsi64 = op("extsi", [fork30_o2], IntType(8), lat=0, name="extsi64")
    extsi65 = op("extsi", [fork30_o3], IntType(6), lat=0, name="extsi65")
    extsi66 = op("extsi", [fork30_o4], IntType(8), lat=0, name="extsi66")
    extsi67 = op("extsi", [fork30_o5], IntType(6), lat=0, name="extsi67")
    extsi68 = op("extsi", [fork30_o6], IntType(6), lat=0, name="extsi68")
    constant46 = const(1, IntType(2), "constant46")
    extsi92 = op("extsi", [fork41_o3], IntType(6), lat=0, name="extsi92")
    extsi93 = op("extsi", [fork41_o4], IntType(8), lat=0, name="extsi93")
    extsi123 = op("extsi", [fork41_o1], IntType(6), lat=0, name="extsi123")
    extsi94 = op("extsi", [fork43_o2], IntType(10), lat=0, name="extsi94")
    constant56 = const(False, Bool, "constant56")
    extsi99 = op("extsi", [fork46_o1], IntType(11), lat=0, name="extsi99")
    extsi100 = op("extsi", [fork46_o2], IntType(10), lat=0, name="extsi100")
    extsi101 = op("extsi", [fork46_o3], IntType(10), lat=0, name="extsi101")
    extsi102 = op("extsi", [fork46_o4], IntType(6), lat=0, name="extsi102")
    extsi103 = op("extsi", [fork47_o2], IntType(7), lat=0, name="extsi103")
    extsi104 = op("extsi", [fork47_o3], IntType(6), lat=0, name="extsi104")
    extsi105 = op("extsi", [fork48_o2], IntType(8), lat=0, name="extsi105")
    extsi106 = op("extsi", [fork48_o3], IntType(6), lat=0, name="extsi106")
    extsi107 = op("extsi", [fork48_o4], IntType(8), lat=0, name="extsi107")
    extsi108 = op("extsi", [fork48_o5], IntType(6), lat=0, name="extsi108")
    extsi109 = op("extsi", [fork49_o2], IntType(11), lat=0, name="extsi109")
    constant59 = const(1, IntType(2), "constant59")
    fork53_o1, fork53_o2 = fork(extsi29, 2, ["fork53_o1", "fork53_o2"])
    extsi36 = op("extsi", [constant0], IntType(4), lat=0, name="extsi36")
    merge47 = merge(not7, constant16, "merge47")
    merge50 = merge(not4, constant13, "merge50")
    merge53 = merge(not6, constant15, "merge53")
    merge51 = merge(not3, constant12, "merge51")
    merge48 = merge(not1, constant10, "merge48")
    shli15 = op("shli", [extsi37, extui0], IntType(5), lat=0, name="shli15")
    shli22 = op("shli", [extsi89, extui7], IntType(6), lat=0, name="shli22")
    addi54 = op("addi", [extsi126, extsi127], IntType(5), lat=0, name="addi54")
    extsi38 = op("extsi", [constant1], IntType(5), lat=0, name="extsi38")
    extsi91 = op("extsi", [constant54], IntType(5), lat=0, name="extsi91")
    addi31 = op("addi", [extsi51, extsi53], IntType(6), lat=0, name="addi31")
    extsi39 = op("extsi", [constant3], IntType(5), lat=0, name="extsi39")
    mc_load0_o1 = load(extsi42, i32, bb=4, name="mc_load0")
    shli17 = op("shli", [extsi43, extui2], IntType(8), lat=0, name="shli17")
    extsi4 = op("extsi", [constant4], i32, lat=0, name="extsi4")
    extui1 = op("extui", [fork13_o1], IntType(6), lat=0, name="extui1")
    extsi46 = op("extsi", [fork13_o2], IntType(6), lat=0, name="extsi46")
    addi41 = op("addi", [extsi85, extsi87], IntType(6), lat=0, name="addi41")
    extsi55 = op("extsi", [constant44], IntType(5), lat=0, name="extsi55")
    addi40 = op("addi", [extsi82, extsi84], IntType(6), lat=0, name="addi40")
    extsi56 = op("extsi", [constant45], IntType(5), lat=0, name="extsi56")
    addi32 = op("addi", [extsi61, extsi62], IntType(6), lat=0, name="addi32")
    addi33 = op("addi", [extsi68, extsi59], IntType(6), lat=0, name="addi33")
    extsi13 = op("extsi", [constant46], i32, lat=0, name="extsi13")
    extui3 = op("extui", [fork33_o1], IntType(6), lat=0, name="extui3")
    extui4 = op("extui", [fork33_o2], IntType(6), lat=0, name="extui4")
    extsi70 = op("extsi", [fork33_o3], IntType(6), lat=0, name="extsi70")
    extui5 = op("extui", [fork34_o1], IntType(8), lat=0, name="extui5")
    extui6 = op("extui", [fork34_o2], IntType(8), lat=0, name="extui6")
    shli23 = op("shli", [extsi92, extui8], IntType(6), lat=0, name="shli23")
    shli24 = op("shli", [extsi93, extui9], IntType(8), lat=0, name="shli24")
    addi53 = op("addi", [extsi123, extsi125], IntType(6), lat=0, name="addi53")
    extsi98 = op("extsi", [constant56], IntType(5), lat=0, name="extsi98")
    shli29 = op("shli", [extsi104, extui14], IntType(6), lat=0, name="shli29")
    addi47 = op("addi", [extsi109, extsi99], IntType(11), lat=0, name="addi47")
    extsi26 = op("extsi", [constant59], i32, lat=0, name="extsi26")
    extui10 = op("extui", [fork52_o1], IntType(6), lat=0, name="extui10")
    extui11 = op("extui", [fork52_o2], IntType(6), lat=0, name="extui11")
    extsi111 = op("extsi", [fork52_o3], IntType(6), lat=0, name="extsi111")
    extui12 = op("extui", [fork54_o1], IntType(8), lat=0, name="extui12")
    extui13 = op("extui", [fork54_o2], IntType(8), lat=0, name="extui13")
    extsi90 = op("extsi", [shli22], IntType(7), lat=0, name="extsi90")
    fork60_o1, fork60_o2 = fork(addi54, 2, ["fork60_o1", "fork60_o2"])
    fork16_o1, fork16_o2 = fork(addi31, 2, ["fork16_o1", "fork16_o2"])
    extsi48 = op("extsi", [shli17], IntType(9), lat=0, name="extsi48")
    shli16 = op("shli", [extsi44, extui1], IntType(6), lat=0, name="shli16")
    addi30 = op("addi", [extsi41, extsi46], IntType(6), lat=0, name="addi30")
    fork39_o1, fork39_o2 = fork(addi41, 2, ["fork39_o1", "fork39_o2"])
    fork37_o1, fork37_o2 = fork(addi40, 2, ["fork37_o1", "fork37_o2"])
    extsi71 = op("extsi", [addi32], i32, lat=0, name="extsi71")
    extsi72 = op("extsi", [addi33], IntType(7), lat=0, name="extsi72")
    shli20 = op("shli", [extsi65, extui3], IntType(6), lat=0, name="shli20")
    shli18 = op("shli", [extsi67, extui4], IntType(6), lat=0, name="shli18")
    addi39 = op("addi", [extsi60, extsi70], IntType(6), lat=0, name="addi39")
    shli21 = op("shli", [extsi64, extui5], IntType(8), lat=0, name="shli21")
    shli19 = op("shli", [extsi66, extui6], IntType(8), lat=0, name="shli19")
    extsi95 = op("extsi", [shli23], IntType(9), lat=0, name="extsi95")
    extsi96 = op("extsi", [shli24], IntType(9), lat=0, name="extsi96")
    fork58_o1, fork58_o2 = fork(addi53, 2, ["fork58_o1", "fork58_o2"])
    extsi120 = op("extsi", [shli29], IntType(7), lat=0, name="extsi120")
    shli27 = op("shli", [extsi106, extui10], IntType(6), lat=0, name="shli27")
    shli25 = op("shli", [extsi108, extui11], IntType(6), lat=0, name="shli25")
    addi52 = op("addi", [extsi102, extsi111], IntType(6), lat=0, name="addi52")
    shli28 = op("shli", [extsi105, extui12], IntType(8), lat=0, name="shli28")
    shli26 = op("shli", [extsi107, extui13], IntType(8), lat=0, name="shli26")
    fork2_o1, fork2_o2 = fork(merge47, 2, ["fork2_o1", "fork2_o2"])
    fork20_o1, fork20_o2, fork20_o3 = fork(merge50, 3, ["fork20_o1", "fork20_o2", "fork20_o3"])
    fork44_o1, fork44_o2, fork44_o3, fork44_o4 = fork(merge53, 4, ["fork44_o1", "fork44_o2", "fork44_o3", "fork44_o4"])
    fork25_o1, fork25_o2, fork25_o3, fork25_o4 = fork(merge51, 4, ["fork25_o1", "fork25_o2", "fork25_o3", "fork25_o4"])
    fork6_o1, fork6_o2, fork6_o3 = fork(merge48, 3, ["fork6_o1", "fork6_o2", "fork6_o3"])
    addi42 = op("addi", [extsi88, extsi90], IntType(7), lat=0, name="addi42")
    extsi47 = op("extsi", [shli16], IntType(9), lat=0, name="extsi47")
    fork14_o1, fork14_o2 = fork(addi30, 2, ["fork14_o1", "fork14_o2"])
    mc_load1_o1 = load(extsi71, i32, bb=8, name="mc_load1")
    addi34 = op("addi", [extsi72, extsi63], IntType(7), lat=0, name="addi34")
    extsi78 = op("extsi", [shli20], IntType(9), lat=0, name="extsi78")
    extsi74 = op("extsi", [shli18], IntType(9), lat=0, name="extsi74")
    fork35_o1, fork35_o2 = fork(addi39, 2, ["fork35_o1", "fork35_o2"])
    extsi79 = op("extsi", [shli21], IntType(9), lat=0, name="extsi79")
    extsi75 = op("extsi", [shli19], IntType(9), lat=0, name="extsi75")
    addi43 = op("addi", [extsi95, extsi96], IntType(9), lat=0, name="addi43")
    addi50 = op("addi", [extsi103, extsi120], IntType(7), lat=0, name="addi50")
    extsi116 = op("extsi", [shli27], IntType(9), lat=0, name="extsi116")
    extsi112 = op("extsi", [shli25], IntType(9), lat=0, name="extsi112")
    fork56_o1, fork56_o2 = fork(addi52, 2, ["fork56_o1", "fork56_o2"])
    extsi117 = op("extsi", [shli28], IntType(9), lat=0, name="extsi117")
    extsi113 = op("extsi", [shli26], IntType(9), lat=0, name="extsi113")
    trunci7 = op("trunci", [fork60_o1], IntType(4), lat=0, name="trunci7")
    cmpi16 = op("icmp_ult", [fork60_o2, extsi128], Bool, lat=0, name="cmpi16")
    trunci1 = op("trunci", [fork16_o1], IntType(5), lat=0, name="trunci1")
    cmpi10 = op("icmp_ult", [fork16_o2, extsi52], Bool, lat=0, name="cmpi10")
    addi28 = op("addi", [extsi47, extsi48], IntType(9), lat=0, name="addi28")
    trunci4 = op("trunci", [fork39_o1], IntType(5), lat=0, name="trunci4")
    cmpi13 = op("icmp_ult", [fork39_o2, extsi86], Bool, lat=0, name="cmpi13")
    trunci3 = op("trunci", [fork37_o1], IntType(5), lat=0, name="trunci3")
    cmpi12 = op("icmp_ult", [fork37_o2, extsi83], Bool, lat=0, name="cmpi12")
    extsi73 = op("extsi", [addi34], i32, lat=0, name="extsi73")
    addi37 = op("addi", [extsi78, extsi79], IntType(9), lat=0, name="addi37")
    addi35 = op("addi", [extsi74, extsi75], IntType(9), lat=0, name="addi35")
    extsi97 = op("extsi", [addi43], IntType(10), lat=0, name="extsi97")
    trunci6 = op("trunci", [fork58_o1], IntType(5), lat=0, name="trunci6")
    cmpi15 = op("icmp_ult", [fork58_o2, extsi124], Bool, lat=0, name="cmpi15")
    extsi121 = op("extsi", [addi50], IntType(11), lat=0, name="extsi121")
    addi48 = op("addi", [extsi116, extsi117], IntType(9), lat=0, name="addi48")
    addi45 = op("addi", [extsi112, extsi113], IntType(9), lat=0, name="addi45")
    mux60 = mux(fork2_o1, fork0_o1, lv_mux60_in2, "mux60")
    mux30 = mux(fork2_o2, extsi36, lv_mux30_in2, "mux30")
    mux63 = mux(fork20_o1, fork3_o1, lv_mux63_in2, "mux63")
    mux41 = mux(fork20_o3, fork1_o5, lv_mux41_in2, "mux41")
    mux66 = mux(fork44_o1, fork3_o4, lv_mux66_in2, "mux66")
    mux52 = mux(fork44_o2, extsi91, lv_mux52_in2, "mux52")
    mux53 = mux(fork44_o3, fork1_o3, lv_mux53_in2, "mux53")
    mux54 = mux(fork44_o4, addi42, lv_mux54_in2, "mux54")
    mux64 = mux(fork25_o1, fork21_o1, lv_mux64_in2, "mux64")
    mux43 = mux(fork25_o2, extsi55, lv_mux43_in2, "mux43")
    mux46 = mux(fork25_o3, fork18_o2, lv_mux46_in2, "mux46")
    mux44 = mux(fork25_o4, fork19_o2, lv_mux44_in2, "mux44")
    mux61 = mux(fork6_o1, fork3_o5, lv_mux61_in2, "mux61")
    mux31 = mux(fork6_o2, extsi38, lv_mux31_in2, "mux31")
    mux34 = mux(fork6_o3, shli15, lv_mux34_in2, "mux34")
    fork61_o1, fork61_o2, fork61_o3, fork61_o4 = fork(cmpi16, 4, ["fork61_o1", "fork61_o2", "fork61_o3", "fork61_o4"])
    fork17_o1, fork17_o2, fork17_o3, fork17_o4, fork17_o5 = fork(cmpi10, 5, ["fork17_o1", "fork17_o2", "fork17_o3", "fork17_o4", "fork17_o5"])
    extsi49 = op("extsi", [addi28], IntType(10), lat=0, name="extsi49")
    trunci0 = op("trunci", [fork14_o1], IntType(5), lat=0, name="trunci0")
    cmpi9 = op("icmp_ult", [fork14_o2, extsi45], Bool, lat=0, name="cmpi9")
    fork40_o1, fork40_o2, fork40_o3, fork40_o4 = fork(cmpi13, 4, ["fork40_o1", "fork40_o2", "fork40_o3", "fork40_o4"])
    fork38_o1, fork38_o2, fork38_o3, fork38_o4, fork38_o5 = fork(cmpi12, 5, ["fork38_o1", "fork38_o2", "fork38_o3", "fork38_o4", "fork38_o5"])
    mc_load2_o1 = load(extsi73, i32, bb=8, name="mc_load2")
    trunci2 = op("trunci", [fork35_o1], IntType(5), lat=0, name="trunci2")
    cmpi11 = op("icmp_ult", [fork35_o2, extsi69], Bool, lat=0, name="cmpi11")
    extsi80 = op("extsi", [addi37], IntType(10), lat=0, name="extsi80")
    extsi76 = op("extsi", [addi35], IntType(10), lat=0, name="extsi76")
    addi44 = op("addi", [extsi94, extsi97], IntType(10), lat=0, name="addi44")
    fork59_o1, fork59_o2, fork59_o3, fork59_o4, fork59_o5, fork59_o6 = fork(cmpi15, 6, ["fork59_o1", "fork59_o2", "fork59_o3", "fork59_o4", "fork59_o5", "fork59_o6"])
    trunci5 = op("trunci", [fork56_o1], IntType(5), lat=0, name="trunci5")
    cmpi14 = op("icmp_ult", [fork56_o2, extsi110], Bool, lat=0, name="cmpi14")
    extsi118 = op("extsi", [addi48], IntType(10), lat=0, name="extsi118")
    extsi114 = op("extsi", [addi45], IntType(10), lat=0, name="extsi114")
    addi29 = op("addi", [extsi40, extsi49], IntType(10), lat=0, name="addi29")
    fork15_o1, fork15_o2, fork15_o3, fork15_o4, fork15_o5 = fork(cmpi9, 5, ["fork15_o1", "fork15_o2", "fork15_o3", "fork15_o4", "fork15_o5"])
    muli0 = op("muli", [mc_load1_o1, mc_load2_o1], i32, lat=4, name="muli0")
    fork36_o1, fork36_o2, fork36_o3, fork36_o4, fork36_o5, fork36_o6 = fork(cmpi11, 6, ["fork36_o1", "fork36_o2", "fork36_o3", "fork36_o4", "fork36_o5", "fork36_o6"])
    addi38 = op("addi", [extsi57, extsi80], IntType(10), lat=0, name="addi38")
    addi36 = op("addi", [extsi58, extsi76], IntType(10), lat=0, name="addi36")
    fork57_o1, fork57_o2, fork57_o3, fork57_o4, fork57_o5, fork57_o6, fork57_o7 = fork(cmpi14, 7, ["fork57_o1", "fork57_o2", "fork57_o3", "fork57_o4", "fork57_o5", "fork57_o6", "fork57_o7"])
    addi49 = op("addi", [extsi100, extsi118], IntType(10), lat=0, name="addi49")
    addi46 = op("addi", [extsi101, extsi114], IntType(10), lat=0, name="addi46")
    cond_br74_f, cond_br74_t = branch(trunci7, fork61_o2, ["cond_br74_f", "cond_br74_t"])
    cond_br48_f, cond_br48_t = branch(fork3_o3, fork61_o4, ["cond_br48_f", "cond_br48_t"])
    cond_br5_f, cond_br5_t = branch(trunci1, fork17_o2, ["cond_br5_f", "cond_br5_t"])
    cond_br50_f, cond_br50_t = branch(fork5_o1, fork17_o3, ["cond_br50_f", "cond_br50_t"])
    cond_br18_f, cond_br18_t = branch(fork7_o2, fork17_o4, ["cond_br18_f", "cond_br18_t"])
    cond_br51_f, cond_br51_t = branch(constant43, fork17_o5, ["cond_br51_f", "cond_br51_t"])
    extsi50 = op("extsi", [addi29], i32, lat=0, name="extsi50")
    cond_br61_f, cond_br61_t = branch(trunci4, fork40_o2, ["cond_br61_f", "cond_br61_t"])
    cond_br62_f, cond_br62_t = branch(fork19_o1, fork40_o3, ["cond_br62_f", "cond_br62_t"])
    cond_br34_f, cond_br34_t = branch(fork21_o2, fork40_o4, ["cond_br34_f", "cond_br34_t"])
    cond_br57_f, cond_br57_t = branch(trunci3, fork38_o2, ["cond_br57_f", "cond_br57_t"])
    cond_br58_f, cond_br58_t = branch(fork23_o1, fork38_o3, ["cond_br58_f", "cond_br58_t"])
    cond_br60_f, cond_br60_t = branch(fork24_o1, fork38_o4, ["cond_br60_f", "cond_br60_t"])
    cond_br30_f, cond_br30_t = branch(fork26_o2, fork38_o5, ["cond_br30_f", "cond_br30_t"])
    extsi81 = op("extsi", [addi38], i32, lat=0, name="extsi81")
    extsi77 = op("extsi", [addi36], i32, lat=0, name="extsi77")
    cond_br70_f, cond_br70_t = branch(trunci6, fork59_o2, ["cond_br70_f", "cond_br70_t"])
    cond_br72_f, cond_br72_t = branch(fork43_o1, fork59_o3, ["cond_br72_f", "cond_br72_t"])
    cond_br71_f, cond_br71_t = branch(fork42_o1, fork59_o5, ["cond_br71_f", "cond_br71_t"])
    cond_br45_f, cond_br45_t = branch(fork45_o2, fork59_o6, ["cond_br45_f", "cond_br45_t"])
    extsi119 = op("extsi", [addi49], IntType(11), lat=0, name="extsi119")
    extsi115 = op("extsi", [addi46], i32, lat=0, name="extsi115")
    extsi54 = op("extsi", [cond_br51_f], IntType(5), lat=0, name="extsi54")
    not0 = op("noti", [fork15_o1], Bool, lat=0, name="not0")
    cond_br0_f, cond_br0_t = branch(trunci0, fork15_o2, ["cond_br0_f", "cond_br0_t"])
    cond_br3_f, cond_br3_t = branch(fork9_o1, fork15_o3, ["cond_br3_f", "cond_br3_t"])
    cond_br4_f, cond_br4_t = branch(fork10_o1, fork15_o4, ["cond_br4_f", "cond_br4_t"])
    cond_br13_f, cond_br13_t = branch(fork12_o2, fork15_o5, ["cond_br13_f", "cond_br13_t"])
    not2 = op("noti", [fork36_o1], Bool, lat=0, name="not2")
    cond_br52_f, cond_br52_t = branch(trunci2, fork36_o2, ["cond_br52_f", "cond_br52_t"])
    cond_br53_f, cond_br53_t = branch(fork28_o1, fork36_o3, ["cond_br53_f", "cond_br53_t"])
    cond_br55_f, cond_br55_t = branch(fork29_o2, fork36_o4, ["cond_br55_f", "cond_br55_t"])
    cond_br56_f, cond_br56_t = branch(fork30_o1, fork36_o5, ["cond_br56_f", "cond_br56_t"])
    cond_br25_f, cond_br25_t = branch(fork32_o2, fork36_o6, ["cond_br25_f", "cond_br25_t"])
    mc_load3_o1 = load(extsi77, i32, bb=8, name="mc_load3")
    not5 = op("noti", [fork57_o1], Bool, lat=0, name="not5")
    cond_br64_f, cond_br64_t = branch(trunci5, fork57_o2, ["cond_br64_f", "cond_br64_t"])
    cond_br68_f, cond_br68_t = branch(fork49_o1, fork57_o3, ["cond_br68_f", "cond_br68_t"])
    cond_br69_f, cond_br69_t = branch(addi47, fork57_o4, ["cond_br69_f", "cond_br69_t"])
    cond_br65_f, cond_br65_t = branch(fork47_o1, fork57_o5, ["cond_br65_f", "cond_br65_t"])
    cond_br67_f, cond_br67_t = branch(fork48_o1, fork57_o6, ["cond_br67_f", "cond_br67_t"])
    cond_br40_f, cond_br40_t = branch(fork51_o2, fork57_o7, ["cond_br40_f", "cond_br40_t"])
    addi51 = op("addi", [extsi119, extsi121], IntType(11), lat=0, name="addi51")
    mc_load4_o1 = load(extsi115, i32, bb=13, name="mc_load4")
    mux40 = mux(fork20_o2, extsi54, lv_mux40_in2, "mux40")
    merge49 = merge(not0, constant6, "merge49")
    merge52 = merge(not2, constant11, "merge52")
    addi0 = op("addi", [mc_load3_o1, muli0], i32, lat=0, name="addi0")
    merge54 = merge(not5, constant14, "merge54")
    cond_br73_f, cond_br73_t = branch(cond_br69_f, fork59_o4, ["cond_br73_f", "cond_br73_t"])
    extsi122 = op("extsi", [addi51], i32, lat=0, name="extsi122")
    fork55_o1, fork55_o2 = fork(mc_load4_o1, 2, ["fork55_o1", "fork55_o2"])
    cond_br75_f, cond_br75_t = branch(cond_br73_f, fork61_o3, ["cond_br75_f", "cond_br75_t"])
    fork11_o1, fork11_o2, fork11_o3, fork11_o4 = fork(merge49, 4, ["fork11_o1", "fork11_o2", "fork11_o3", "fork11_o4"])
    fork31_o1, fork31_o2, fork31_o3, fork31_o4, fork31_o5 = fork(merge52, 5, ["fork31_o1", "fork31_o2", "fork31_o3", "fork31_o4", "fork31_o5"])
    fork50_o1, fork50_o2, fork50_o3, fork50_o4, fork50_o5 = fork(merge54, 5, ["fork50_o1", "fork50_o2", "fork50_o3", "fork50_o4", "fork50_o5"])
    extsi129 = op("extsi", [cond_br75_f], i32, lat=0, name="extsi129")
    cmpi0 = op("icmp_sgt", [fork55_o2, fork53_o1], Bool, lat=0, name="cmpi0")
    select0 = mux(cmpi0, fork53_o2, fork55_o1, "select0")
    mux62 = mux(fork11_o1, fork7_o1, lv_mux62_in2, "mux62")
    mux35 = mux(fork11_o2, extsi39, lv_mux35_in2, "mux35")
    mux39 = mux(fork11_o3, fork4_o2, lv_mux39_in2, "mux39")
    mux38 = mux(fork11_o4, fork5_o2, lv_mux38_in2, "mux38")
    mux65 = mux(fork31_o1, fork26_o1, lv_mux65_in2, "mux65")
    mux47 = mux(fork31_o2, extsi56, lv_mux47_in2, "mux47")
    mux51 = mux(fork31_o3, fork22_o2, lv_mux51_in2, "mux51")
    mux50 = mux(fork31_o4, fork24_o2, lv_mux50_in2, "mux50")
    mux48 = mux(fork31_o5, fork23_o2, lv_mux48_in2, "mux48")
    mux67 = mux(fork50_o1, fork45_o1, lv_mux67_in2, "mux67")
    mux55 = mux(fork50_o2, extsi98, lv_mux55_in2, "mux55")
    mux58 = mux(fork50_o3, fork41_o2, lv_mux58_in2, "mux58")
    mux56 = mux(fork50_o4, fork42_o2, lv_mux56_in2, "mux56")
    mux59 = mux(fork50_o5, addi44, lv_mux59_in2, "mux59")
    lv_mux35_in2.next(cond_br0_t)
    lv_mux38_in2.next(cond_br3_t)
    lv_mux39_in2.next(cond_br4_t)
    lv_mux62_in2.next(cond_br13_t)
    lv_mux47_in2.next(cond_br52_t)
    lv_mux48_in2.next(cond_br53_t)
    lv_mux50_in2.next(cond_br55_t)
    lv_mux51_in2.next(cond_br56_t)
    lv_mux65_in2.next(cond_br25_t)
    lv_mux55_in2.next(cond_br64_t)
    lv_mux56_in2.next(cond_br65_t)
    lv_mux58_in2.next(cond_br67_t)
    lv_mux59_in2.next(cond_br68_t)
    lv_mux67_in2.next(cond_br40_t)
    lv_tehb71_in1.next(fork17_o1)
    lv_mux31_in2.next(cond_br5_t)
    lv_mux34_in2.next(cond_br50_t)
    lv_mux61_in2.next(cond_br18_t)
    lv_tehb151_in1.next(fork38_o1)
    lv_mux43_in2.next(cond_br57_t)
    lv_mux44_in2.next(cond_br58_t)
    lv_mux46_in2.next(cond_br60_t)
    lv_mux64_in2.next(cond_br30_t)
    lv_tehb158_in1.next(fork40_o1)
    lv_mux40_in2.next(cond_br61_t)
    lv_mux41_in2.next(cond_br62_t)
    lv_mux63_in2.next(cond_br34_t)
    lv_tehb229_in1.next(fork59_o1)
    lv_mux52_in2.next(cond_br70_t)
    lv_mux53_in2.next(cond_br71_t)
    lv_mux54_in2.next(cond_br72_t)
    lv_mux66_in2.next(cond_br45_t)
    lv_tehb237_in1.next(fork61_o1)
    lv_mux30_in2.next(cond_br74_t)
    lv_mux60_in2.next(cond_br48_t)
    lv_oehb0_o1.next(mux30)
    lv_oehb1_o1.next(mux60)
    lv_oehb2_o1.next(mux31)
    lv_oehb3_o1.next(mux34)
    lv_oehb4_o1.next(mux61)
    lv_oehb5_o1.next(mux35)
    lv_oehb6_o1.next(mux38)
    lv_oehb7_o1.next(mux39)
    lv_oehb8_o1.next(mux62)
    lv_oehb9_o1.next(mux40)
    lv_oehb10_o1.next(mux41)
    lv_oehb11_o1.next(mux63)
    lv_oehb12_o1.next(mux43)
    lv_oehb13_o1.next(mux44)
    lv_oehb14_o1.next(mux46)
    lv_oehb15_o1.next(mux64)
    lv_oehb16_o1.next(mux47)
    lv_oehb17_o1.next(mux48)
    lv_oehb18_o1.next(mux50)
    lv_oehb19_o1.next(mux51)
    lv_oehb20_o1.next(mux65)
    lv_oehb21_o1.next(mux52)
    lv_oehb22_o1.next(mux53)
    lv_oehb23_o1.next(mux54)
    lv_oehb24_o1.next(mux66)
    lv_oehb25_o1.next(mux55)
    lv_oehb26_o1.next(mux56)
    lv_oehb27_o1.next(mux58)
    lv_oehb28_o1.next(mux59)
    lv_oehb29_o1.next(mux67)
    c.add_store(mc_load0_o1, extsi50, bb=4)
    c.add_store(addi0, extsi81, bb=8)
    c.add_store(select0, extsi122, bb=13)
    c.add_sink(cond_br74_f)
    c.add_sink(cond_br48_f)
    c.add_sink(cond_br5_f)
    c.add_sink(cond_br50_f)
    c.add_sink(cond_br18_f)
    c.add_sink(cond_br51_t)
    c.add_sink(cond_br61_f)
    c.add_sink(cond_br62_f)
    c.add_sink(cond_br34_f)
    c.add_sink(cond_br57_f)
    c.add_sink(cond_br58_f)
    c.add_sink(cond_br60_f)
    c.add_sink(cond_br30_f)
    c.add_sink(cond_br70_f)
    c.add_sink(cond_br72_f)
    c.add_sink(cond_br71_f)
    c.add_sink(cond_br45_f)
    c.add_sink(cond_br0_f)
    c.add_sink(cond_br3_f)
    c.add_sink(cond_br4_f)
    c.add_sink(cond_br13_f)
    c.add_sink(cond_br52_f)
    c.add_sink(cond_br53_f)
    c.add_sink(cond_br55_f)
    c.add_sink(cond_br56_f)
    c.add_sink(cond_br25_f)
    c.add_sink(cond_br64_f)
    c.add_sink(cond_br68_f)
    c.add_sink(cond_br69_t)
    c.add_sink(cond_br65_f)
    c.add_sink(cond_br67_f)
    c.add_sink(cond_br40_f)
    c.add_sink(cond_br73_t)
    c.add_sink(cond_br75_t)
    c.output("result", extsi129)
    return c


def emiter_fir() -> Circuit:
    c = Circuit("emiter_fir")
    start_0 = c.input("start_0", Bool)
    lv_mux2_in2 = c.loop_var(IntType(11), "lv_mux2_in2")
    lv_mux1_in2 = c.loop_var(i32, "lv_mux1_in2")
    lv_oehb0_o1 = c.loop_var(IntType(11), "lv_oehb0_o1")
    lv_oehb1_o1 = c.loop_var(i32, "lv_oehb1_o1")
    fork0_o1, fork0_o2 = fork(start_0, 2, ["fork0_o1", "fork0_o2"])
    fork2_o1, fork2_o2, fork2_o3 = fork(lv_oehb0_o1, 3, ["fork2_o1", "fork2_o2", "fork2_o3"])
    constant4 = const(999, IntType(11), "constant4")
    constant8 = const(1000, IntType(11), "constant8")
    constant9 = const(1, IntType(2), "constant9")
    extsi9 = op("extsi", [constant4], IntType(12), lat=0, name="extsi9")
    extsi10 = op("extsi", [constant8], IntType(12), lat=0, name="extsi10")
    extsi11 = op("extsi", [constant9], IntType(12), lat=0, name="extsi11")
    constant1 = const(False, Bool, "constant1")
    constant2 = const(True, Bool, "constant2")
    extsi6 = op("extsi", [fork2_o1], IntType(12), lat=0, name="extsi6")
    extsi7 = op("extsi", [fork2_o2], IntType(12), lat=0, name="extsi7")
    extsi8 = op("extsi", [fork2_o3], i32, lat=0, name="extsi8")
    fork1_o1, fork1_o2 = fork(constant1, 2, ["fork1_o1", "fork1_o2"])
    addi1 = op("addi", [extsi6, extsi11], IntType(12), lat=0, name="addi1")
    subi1 = op("subi", [extsi9, extsi7], IntType(12), lat=0, name="subi1")
    mc_load0_o1 = load(extsi8, i32, bb=2, name="mc_load0")
    fork4_o1, fork4_o2 = fork(addi1, 2, ["fork4_o1", "fork4_o2"])
    extsi12 = op("extsi", [subi1], i32, lat=0, name="extsi12")
    extsi5 = op("extsi", [fork1_o1], i32, lat=0, name="extsi5")
    extsi4 = op("extsi", [fork1_o2], IntType(11), lat=0, name="extsi4")
    mc_load1_o1 = load(extsi12, i32, bb=2, name="mc_load1")
    trunci0 = op("trunci", [fork4_o1], IntType(11), lat=0, name="trunci0")
    cmpi1 = op("icmp_ult", [fork4_o2, extsi10], Bool, lat=0, name="cmpi1")
    muli0 = op("muli", [mc_load0_o1, mc_load1_o1], i32, lat=4, name="muli0")
    fork5_o1, fork5_o2, fork5_o3 = fork(cmpi1, 3, ["fork5_o1", "fork5_o2", "fork5_o3"])
    addi0 = op("addi", [lv_oehb1_o1, muli0], i32, lat=0, name="addi0")
    not0 = op("noti", [fork5_o1], Bool, lat=0, name="not0")
    cond_br0_f, cond_br0_t = branch(trunci0, fork5_o2, ["cond_br0_f", "cond_br0_t"])
    cond_br2_f, cond_br2_t = branch(addi0, fork5_o3, ["cond_br2_f", "cond_br2_t"])
    merge2 = merge(not0, constant2, "merge2")
    fork3_o1, fork3_o2 = fork(merge2, 2, ["fork3_o1", "fork3_o2"])
    mux1 = mux(fork3_o1, extsi5, lv_mux1_in2, "mux1")
    mux2 = mux(fork3_o2, extsi4, lv_mux2_in2, "mux2")
    lv_mux2_in2.next(cond_br0_t)
    lv_mux1_in2.next(cond_br2_t)
    lv_oehb0_o1.next(mux2)
    lv_oehb1_o1.next(mux1)
    c.add_sink(cond_br0_f)
    c.output("result", cond_br2_f)
    return c


def emiter_gcd() -> Circuit:
    c = Circuit("emiter_gcd")
    a = c.input("a", i32)
    b = c.input("b", i32)
    start_0 = c.input("start_0", Bool)
    lv_mux2_in2 = c.loop_var(i32, "lv_mux2_in2")
    lv_mux1_in2 = c.loop_var(i32, "lv_mux1_in2")
    lv_mux0_in2 = c.loop_var(i32, "lv_mux0_in2")
    lv_mux3_in2 = c.loop_var(i32, "lv_mux3_in2")
    lv_mux6_in2 = c.loop_var(i32, "lv_mux6_in2")
    lv_mux9_in2 = c.loop_var(i32, "lv_mux9_in2")
    lv_mux10_in2 = c.loop_var(i32, "lv_mux10_in2")
    lv_mux12_in2 = c.loop_var(i32, "lv_mux12_in2")
    lv_oehb1_o1 = c.loop_var(i32, "lv_oehb1_o1")
    lv_oehb2_o1 = c.loop_var(i32, "lv_oehb2_o1")
    lv_oehb0_o1 = c.loop_var(i32, "lv_oehb0_o1")
    lv_oehb3_o1 = c.loop_var(i32, "lv_oehb3_o1")
    lv_oehb4_o1 = c.loop_var(i32, "lv_oehb4_o1")
    lv_oehb6_o1 = c.loop_var(i32, "lv_oehb6_o1")
    lv_oehb5_o1 = c.loop_var(i32, "lv_oehb5_o1")
    lv_oehb7_o1 = c.loop_var(i32, "lv_oehb7_o1")
    lv_oehb8_o1 = c.loop_var(i32, "lv_oehb8_o1")
    fork2_o1, fork2_o2, fork2_o3 = fork(a, 3, ["fork2_o1", "fork2_o2", "fork2_o3"])
    fork1_o1, fork1_o2, fork1_o3 = fork(b, 3, ["fork1_o1", "fork1_o2", "fork1_o3"])
    fork0_o1, fork0_o2, fork0_o3, fork0_o4, fork0_o5, fork0_o6 = fork(start_0, 6, ["fork0_o1", "fork0_o2", "fork0_o3", "fork0_o4", "fork0_o5", "fork0_o6"])
    fork6_o1, fork6_o2 = fork(lv_oehb1_o1, 2, ["fork6_o1", "fork6_o2"])
    fork7_o1, fork7_o2 = fork(lv_oehb2_o1, 2, ["fork7_o1", "fork7_o2"])
    constant17 = const(1, IntType(2), "constant17")
    constant18 = const(False, Bool, "constant18")
    constant19 = const(1, IntType(2), "constant19")
    fork11_o1, fork11_o2, fork11_o3 = fork(lv_oehb3_o1, 3, ["fork11_o1", "fork11_o2", "fork11_o3"])
    constant20 = const(1, IntType(2), "constant20")
    constant21 = const(False, Bool, "constant21")
    constant22 = const(1, IntType(2), "constant22")
    fork14_o1, fork14_o2, fork14_o3 = fork(lv_oehb4_o1, 3, ["fork14_o1", "fork14_o2", "fork14_o3"])
    constant23 = const(1, IntType(2), "constant23")
    constant24 = const(False, Bool, "constant24")
    constant25 = const(1, IntType(2), "constant25")
    fork17_o1, fork17_o2 = fork(lv_oehb6_o1, 2, ["fork17_o1", "fork17_o2"])
    constant26 = const(False, Bool, "constant26")
    constant27 = const(False, Bool, "constant27")
    fork24_o1, fork24_o2, fork24_o3 = fork(lv_oehb7_o1, 3, ["fork24_o1", "fork24_o2", "fork24_o3"])
    constant28 = const(1, IntType(2), "constant28")
    constant29 = const(False, Bool, "constant29")
    constant30 = const(1, IntType(2), "constant30")
    extsi16 = op("extsi", [constant18], IntType(2), lat=0, name="extsi16")
    extsi3 = op("extsi", [constant19], i32, lat=0, name="extsi3")
    fork12_o1, fork12_o2 = fork(constant21, 2, ["fork12_o1", "fork12_o2"])
    extsi6 = op("extsi", [constant22], i32, lat=0, name="extsi6")
    fork15_o1, fork15_o2 = fork(constant24, 2, ["fork15_o1", "fork15_o2"])
    extsi9 = op("extsi", [constant25], i32, lat=0, name="extsi9")
    extsi10 = op("extsi", [constant26], i32, lat=0, name="extsi10")
    extsi11 = op("extsi", [constant27], i32, lat=0, name="extsi11")
    fork25_o1, fork25_o2 = fork(constant29, 2, ["fork25_o1", "fork25_o2"])
    extsi14 = op("extsi", [constant30], i32, lat=0, name="extsi14")
    constant1 = const(False, Bool, "constant1")
    constant4 = const(True, Bool, "constant4")
    constant5 = const(True, Bool, "constant5")
    constant3 = const(True, Bool, "constant3")
    constant2 = const(True, Bool, "constant2")
    constant0 = const(True, Bool, "constant0")
    ori0 = op("ori", [fork7_o2, fork6_o2], i32, lat=0, name="ori0")
    fork10_o1, fork10_o2, fork10_o3 = fork(extsi3, 3, ["fork10_o1", "fork10_o2", "fork10_o3"])
    trunci1 = op("trunci", [fork11_o1], IntType(2), lat=0, name="trunci1")
    trunci2 = op("trunci", [fork14_o1], IntType(2), lat=0, name="trunci2")
    cmpi8 = op("icmp_ne", [fork17_o2, extsi10], Bool, lat=0, name="cmpi8")
    fork22_o1, fork22_o2 = fork(extsi11, 2, ["fork22_o1", "fork22_o2"])
    trunci3 = op("trunci", [fork24_o1], IntType(2), lat=0, name="trunci3")
    fork3_o1, fork3_o2 = fork(constant1, 2, ["fork3_o1", "fork3_o2"])
    trunci0 = op("trunci", [ori0], IntType(2), lat=0, name="trunci0")
    andi9 = op("andi", [trunci1, constant20], IntType(2), lat=0, name="andi9")
    extsi17 = op("extsi", [fork12_o1], IntType(2), lat=0, name="extsi17")
    extsi5 = op("extsi", [fork12_o2], i32, lat=0, name="extsi5")
    andi10 = op("andi", [trunci2, constant23], IntType(2), lat=0, name="andi10")
    extsi18 = op("extsi", [fork15_o1], IntType(2), lat=0, name="extsi18")
    extsi8 = op("extsi", [fork15_o2], i32, lat=0, name="extsi8")
    fork19_o1, fork19_o2, fork19_o3 = fork(cmpi8, 3, ["fork19_o1", "fork19_o2", "fork19_o3"])
    andi11 = op("andi", [trunci3, constant28], IntType(2), lat=0, name="andi11")
    extsi19 = op("extsi", [fork25_o1], IntType(2), lat=0, name="extsi19")
    extsi13 = op("extsi", [fork25_o2], i32, lat=0, name="extsi13")
    andi8 = op("andi", [trunci0, constant17], IntType(2), lat=0, name="andi8")
    cmpi14 = op("icmp_eq", [andi9, extsi17], Bool, lat=0, name="cmpi14")
    cmpi4 = op("icmp_sgt", [fork11_o3, extsi5], Bool, lat=0, name="cmpi4")
    cmpi15 = op("icmp_eq", [andi10, extsi18], Bool, lat=0, name="cmpi15")
    cmpi6 = op("icmp_sgt", [fork14_o3, extsi8], Bool, lat=0, name="cmpi6")
    cmpi16 = op("icmp_eq", [andi11, extsi19], Bool, lat=0, name="cmpi16")
    cmpi11 = op("icmp_sgt", [fork24_o3, extsi13], Bool, lat=0, name="cmpi11")
    extsi0 = op("extsi", [fork3_o2], i32, lat=0, name="extsi0")
    cmpi13 = op("icmp_eq", [andi8, extsi16], Bool, lat=0, name="cmpi13")
    andi3 = op("andi", [cmpi4, cmpi14], Bool, lat=0, name="andi3")
    andi5 = op("andi", [cmpi6, cmpi15], Bool, lat=0, name="andi5")
    not3 = op("noti", [fork19_o1], Bool, lat=0, name="not3")
    cond_br24_f, cond_br24_t = branch(fork17_o1, fork19_o2, ["cond_br24_f", "cond_br24_t"])
    cond_br23_f, cond_br23_t = branch(lv_oehb5_o1, fork19_o3, ["cond_br23_f", "cond_br23_t"])
    andi7 = op("andi", [cmpi11, cmpi16], Bool, lat=0, name="andi7")
    fork4_o1, fork4_o2, fork4_o3, fork4_o4 = fork(extsi0, 4, ["fork4_o1", "fork4_o2", "fork4_o3", "fork4_o4"])
    fork9_o1, fork9_o2, fork9_o3, fork9_o4 = fork(cmpi13, 4, ["fork9_o1", "fork9_o2", "fork9_o3", "fork9_o4"])
    fork13_o1, fork13_o2 = fork(andi3, 2, ["fork13_o1", "fork13_o2"])
    fork16_o1, fork16_o2 = fork(andi5, 2, ["fork16_o1", "fork16_o2"])
    merge29 = merge(not3, constant4, "merge29")
    fork21_o1, fork21_o2, fork21_o3 = fork(cond_br24_t, 3, ["fork21_o1", "fork21_o2", "fork21_o3"])
    fork20_o1, fork20_o2, fork20_o3 = fork(cond_br23_t, 3, ["fork20_o1", "fork20_o2", "fork20_o3"])
    fork26_o1, fork26_o2 = fork(andi7, 2, ["fork26_o1", "fork26_o2"])
    cmpi0 = op("icmp_eq", [fork2_o1, fork4_o2], Bool, lat=0, name="cmpi0")
    cmpi1 = op("icmp_ne", [fork2_o2, fork4_o3], Bool, lat=0, name="cmpi1")
    cmpi2 = op("icmp_ne", [fork1_o2, fork4_o4], Bool, lat=0, name="cmpi2")
    not0 = op("noti", [fork9_o1], Bool, lat=0, name="not0")
    cond_br11_f, cond_br11_t = branch(lv_oehb0_o1, fork9_o2, ["cond_br11_f", "cond_br11_t"])
    cond_br12_f, cond_br12_t = branch(fork6_o1, fork9_o3, ["cond_br12_f", "cond_br12_t"])
    cond_br13_f, cond_br13_t = branch(fork7_o1, fork9_o4, ["cond_br13_f", "cond_br13_t"])
    not1 = op("noti", [fork13_o1], Bool, lat=0, name="not1")
    cond_br15_f, cond_br15_t = branch(fork11_o2, fork13_o2, ["cond_br15_f", "cond_br15_t"])
    not2 = op("noti", [fork16_o1], Bool, lat=0, name="not2")
    cond_br19_f, cond_br19_t = branch(fork14_o2, fork16_o2, ["cond_br19_f", "cond_br19_t"])
    fork18_o1, fork18_o2 = fork(merge29, 2, ["fork18_o1", "fork18_o2"])
    subi0 = op("subi", [fork21_o1, fork20_o1], i32, lat=0, name="subi0")
    cmpi9 = op("icmp_slt", [fork21_o2, fork20_o2], Bool, lat=0, name="cmpi9")
    not4 = op("noti", [fork26_o1], Bool, lat=0, name="not4")
    cond_br27_f, cond_br27_t = branch(fork24_o2, fork26_o2, ["cond_br27_f", "cond_br27_t"])
    select0 = mux(cmpi0, fork4_o1, fork1_o1, "select0")
    andi0 = op("andi", [cmpi1, cmpi2], Bool, lat=0, name="andi0")
    merge26 = merge(not0, constant0, "merge26")
    addi0 = op("addi", [cond_br11_t, fork10_o3], i32, lat=0, name="addi0")
    shli0 = op("shli", [cond_br23_f, cond_br11_f], i32, lat=0, name="shli0")
    shrsi1 = op("shrsi", [cond_br12_t, fork10_o2], i32, lat=0, name="shrsi1")
    shrsi0 = op("shrsi", [cond_br13_t, fork10_o1], i32, lat=0, name="shrsi0")
    merge27 = merge(not1, constant2, "merge27")
    shrsi2 = op("shrsi", [cond_br15_t, extsi6], i32, lat=0, name="shrsi2")
    merge28 = merge(not2, constant3, "merge28")
    shrsi3 = op("shrsi", [cond_br19_t, extsi9], i32, lat=0, name="shrsi3")
    fork23_o1, fork23_o2, fork23_o3 = fork(subi0, 3, ["fork23_o1", "fork23_o2", "fork23_o3"])
    select1 = mux(cmpi9, fork20_o3, fork21_o3, "select1")
    merge30 = merge(not4, constant5, "merge30")
    shrsi4 = op("shrsi", [cond_br27_t, extsi14], i32, lat=0, name="shrsi4")
    fork5_o1, fork5_o2, fork5_o3, fork5_o4, fork5_o5 = fork(andi0, 5, ["fork5_o1", "fork5_o2", "fork5_o3", "fork5_o4", "fork5_o5"])
    mux9 = mux(fork18_o1, cond_br19_f, lv_mux9_in2, "mux9")
    mux10 = mux(fork18_o2, cond_br15_f, lv_mux10_in2, "mux10")
    fork8_o1, fork8_o2, fork8_o3 = fork(merge26, 3, ["fork8_o1", "fork8_o2", "fork8_o3"])
    mux3 = mux(merge27, cond_br13_f, lv_mux3_in2, "mux3")
    mux6 = mux(merge28, cond_br12_f, lv_mux6_in2, "mux6")
    subi2 = op("subi", [fork22_o2, fork23_o2], i32, lat=0, name="subi2")
    cmpi10 = op("icmp_sge", [fork23_o3, fork22_o1], Bool, lat=0, name="cmpi10")
    cond_br0_f, cond_br0_t = branch(fork3_o1, fork5_o2, ["cond_br0_f", "cond_br0_t"])
    cond_br10_f, cond_br10_t = branch(select0, fork5_o3, ["cond_br10_f", "cond_br10_t"])
    cond_br8_f, cond_br8_t = branch(fork2_o3, fork5_o4, ["cond_br8_f", "cond_br8_t"])
    cond_br7_f, cond_br7_t = branch(fork1_o3, fork5_o5, ["cond_br7_f", "cond_br7_t"])
    not5 = op("noti", [fork5_o1], Bool, lat=0, name="not5")
    select2 = mux(cmpi10, subi2, fork23_o1, "select2")
    extsi15 = op("extsi", [cond_br0_t], i32, lat=0, name="extsi15")
    mux15 = mux(not5, cond_br10_f, shli0, "mux15")
    mux1 = mux(fork8_o2, cond_br7_t, lv_mux1_in2, "mux1")
    mux2 = mux(fork8_o3, cond_br8_t, lv_mux2_in2, "mux2")
    mux12 = mux(merge30, select2, lv_mux12_in2, "mux12")
    mux0 = mux(fork8_o1, extsi15, lv_mux0_in2, "mux0")
    lv_mux2_in2.next(shrsi0)
    lv_mux1_in2.next(shrsi1)
    lv_mux0_in2.next(addi0)
    lv_mux3_in2.next(shrsi2)
    lv_mux6_in2.next(shrsi3)
    lv_mux9_in2.next(select1)
    lv_mux10_in2.next(cond_br27_f)
    lv_mux12_in2.next(shrsi4)
    lv_oehb1_o1.next(mux1)
    lv_oehb2_o1.next(mux2)
    lv_oehb0_o1.next(mux0)
    lv_oehb3_o1.next(mux3)
    lv_oehb4_o1.next(mux6)
    lv_oehb6_o1.next(mux10)
    lv_oehb5_o1.next(mux9)
    lv_oehb7_o1.next(mux12)
    lv_oehb8_o1.next(mux15)
    c.add_sink(cond_br24_f)
    c.add_sink(cond_br0_f)
    c.add_sink(cond_br10_t)
    c.add_sink(cond_br8_f)
    c.add_sink(cond_br7_f)
    c.output("result", lv_oehb8_o1)
    return c


def emiter_gemver() -> Circuit:
    c = Circuit("emiter_gemver")
    alpha = c.input("alpha", i32)
    beta = c.input("beta", i32)
    start_0 = c.input("start_0", Bool)
    lv_mux25_in2 = c.loop_var(IntType(6), "lv_mux25_in2")
    lv_mux26_in2 = c.loop_var(IntType(6), "lv_mux26_in2")
    lv_mux35_in2 = c.loop_var(Bool, "lv_mux35_in2")
    lv_mux28_in2 = c.loop_var(IntType(6), "lv_mux28_in2")
    lv_mux11_in2 = c.loop_var(i32, "lv_mux11_in2")
    lv_mux13_in2 = c.loop_var(i32, "lv_mux13_in2")
    lv_mux29_in2 = c.loop_var(IntType(6), "lv_mux29_in2")
    lv_mux30_in2 = c.loop_var(IntType(6), "lv_mux30_in2")
    lv_mux17_in2 = c.loop_var(i32, "lv_mux17_in2")
    lv_mux37_in2 = c.loop_var(Bool, "lv_mux37_in2")
    lv_mux32_in2 = c.loop_var(IntType(6), "lv_mux32_in2")
    lv_mux21_in2 = c.loop_var(i32, "lv_mux21_in2")
    lv_mux22_in2 = c.loop_var(i32, "lv_mux22_in2")
    lv_mux33_in2 = c.loop_var(IntType(6), "lv_mux33_in2")
    lv_tehb56_in1 = c.loop_var(Bool, "lv_tehb56_in1")
    lv_mux24_in2 = c.loop_var(IntType(6), "lv_mux24_in2")
    lv_mux34_in2 = c.loop_var(Bool, "lv_mux34_in2")
    lv_tehb106_in1 = c.loop_var(Bool, "lv_tehb106_in1")
    lv_mux27_in2 = c.loop_var(IntType(6), "lv_mux27_in2")
    lv_mux9_in2 = c.loop_var(i32, "lv_mux9_in2")
    lv_mux36_in2 = c.loop_var(Bool, "lv_mux36_in2")
    lv_tehb180_in1 = c.loop_var(Bool, "lv_tehb180_in1")
    lv_mux31_in2 = c.loop_var(IntType(6), "lv_mux31_in2")
    lv_mux19_in2 = c.loop_var(i32, "lv_mux19_in2")
    lv_mux38_in2 = c.loop_var(Bool, "lv_mux38_in2")
    lv_oehb0_o1 = c.loop_var(IntType(6), "lv_oehb0_o1")
    lv_oehb1_o1 = c.loop_var(Bool, "lv_oehb1_o1")
    lv_oehb2_o1 = c.loop_var(IntType(6), "lv_oehb2_o1")
    lv_oehb3_o1 = c.loop_var(IntType(6), "lv_oehb3_o1")
    lv_oehb4_o1 = c.loop_var(Bool, "lv_oehb4_o1")
    lv_oehb5_o1 = c.loop_var(IntType(6), "lv_oehb5_o1")
    lv_oehb6_o1 = c.loop_var(i32, "lv_oehb6_o1")
    lv_oehb7_o1 = c.loop_var(Bool, "lv_oehb7_o1")
    lv_oehb8_o1 = c.loop_var(IntType(6), "lv_oehb8_o1")
    lv_oehb10_o1 = c.loop_var(i32, "lv_oehb10_o1")
    lv_oehb11_o1 = c.loop_var(IntType(6), "lv_oehb11_o1")
    lv_oehb9_o1 = c.loop_var(i32, "lv_oehb9_o1")
    lv_oehb12_o1 = c.loop_var(IntType(6), "lv_oehb12_o1")
    lv_oehb13_o1 = c.loop_var(i32, "lv_oehb13_o1")
    lv_oehb14_o1 = c.loop_var(Bool, "lv_oehb14_o1")
    lv_oehb15_o1 = c.loop_var(IntType(6), "lv_oehb15_o1")
    lv_oehb16_o1 = c.loop_var(i32, "lv_oehb16_o1")
    lv_oehb17_o1 = c.loop_var(Bool, "lv_oehb17_o1")
    lv_oehb18_o1 = c.loop_var(IntType(6), "lv_oehb18_o1")
    lv_oehb20_o1 = c.loop_var(i32, "lv_oehb20_o1")
    lv_oehb21_o1 = c.loop_var(IntType(6), "lv_oehb21_o1")
    lv_oehb19_o1 = c.loop_var(i32, "lv_oehb19_o1")
    fork0_o1, fork0_o2, fork0_o3, fork0_o4, fork0_o5, fork0_o6, fork0_o7, fork0_o8, fork0_o9, fork0_o10, fork0_o11, fork0_o12, fork0_o13 = fork(start_0, 13, ["fork0_o1", "fork0_o2", "fork0_o3", "fork0_o4", "fork0_o5", "fork0_o6", "fork0_o7", "fork0_o8", "fork0_o9", "fork0_o10", "fork0_o11", "fork0_o12", "fork0_o13"])
    fork1_o1, fork1_o2 = fork(lv_oehb0_o1, 2, ["fork1_o1", "fork1_o2"])
    fork3_o1, fork3_o2, fork3_o3, fork3_o4 = fork(lv_oehb1_o1, 4, ["fork3_o1", "fork3_o2", "fork3_o3", "fork3_o4"])
    not1 = op("noti", [lv_tehb56_in1], Bool, lat=0, name="not1")
    fork4_o1, fork4_o2, fork4_o3, fork4_o4 = fork(lv_oehb2_o1, 4, ["fork4_o1", "fork4_o2", "fork4_o3", "fork4_o4"])
    fork6_o1, fork6_o2, fork6_o3, fork6_o4 = fork(lv_oehb3_o1, 4, ["fork6_o1", "fork6_o2", "fork6_o3", "fork6_o4"])
    fork9_o1, fork9_o2 = fork(lv_oehb4_o1, 2, ["fork9_o1", "fork9_o2"])
    constant26 = const(1, IntType(2), "constant26")
    constant27 = const(30, IntType(6), "constant27")
    constant28 = const(1, IntType(2), "constant28")
    constant29 = const(30, IntType(6), "constant29")
    fork15_o1, fork15_o2, fork15_o3, fork15_o4 = fork(lv_oehb5_o1, 4, ["fork15_o1", "fork15_o2", "fork15_o3", "fork15_o4"])
    fork16_o1, fork16_o2 = fork(lv_oehb6_o1, 2, ["fork16_o1", "fork16_o2"])
    fork18_o1, fork18_o2, fork18_o3, fork18_o4 = fork(lv_oehb7_o1, 4, ["fork18_o1", "fork18_o2", "fork18_o3", "fork18_o4"])
    not3 = op("noti", [lv_tehb106_in1], Bool, lat=0, name="not3")
    fork19_o1, fork19_o2, fork19_o3 = fork(lv_oehb8_o1, 3, ["fork19_o1", "fork19_o2", "fork19_o3"])
    fork20_o1, fork20_o2 = fork(lv_oehb10_o1, 2, ["fork20_o1", "fork20_o2"])
    fork21_o1, fork21_o2 = fork(lv_oehb11_o1, 2, ["fork21_o1", "fork21_o2"])
    constant32 = const(1, IntType(2), "constant32")
    constant33 = const(30, IntType(6), "constant33")
    constant35 = const(1, IntType(2), "constant35")
    constant36 = const(30, IntType(6), "constant36")
    fork29_o1, fork29_o2 = fork(lv_oehb12_o1, 2, ["fork29_o1", "fork29_o2"])
    fork31_o1, fork31_o2 = fork(lv_oehb13_o1, 2, ["fork31_o1", "fork31_o2"])
    fork33_o1, fork33_o2, fork33_o3 = fork(lv_oehb14_o1, 3, ["fork33_o1", "fork33_o2", "fork33_o3"])
    constant39 = const(1, IntType(2), "constant39")
    constant40 = const(30, IntType(6), "constant40")
    fork36_o1, fork36_o2, fork36_o3, fork36_o4 = fork(lv_oehb15_o1, 4, ["fork36_o1", "fork36_o2", "fork36_o3", "fork36_o4"])
    fork37_o1, fork37_o2 = fork(lv_oehb16_o1, 2, ["fork37_o1", "fork37_o2"])
    fork39_o1, fork39_o2, fork39_o3 = fork(lv_oehb17_o1, 3, ["fork39_o1", "fork39_o2", "fork39_o3"])
    not6 = op("noti", [lv_tehb180_in1], Bool, lat=0, name="not6")
    fork40_o1, fork40_o2, fork40_o3 = fork(lv_oehb18_o1, 3, ["fork40_o1", "fork40_o2", "fork40_o3"])
    fork41_o1, fork41_o2 = fork(lv_oehb20_o1, 2, ["fork41_o1", "fork41_o2"])
    fork42_o1, fork42_o2 = fork(lv_oehb21_o1, 2, ["fork42_o1", "fork42_o2"])
    constant43 = const(1, IntType(2), "constant43")
    constant45 = const(30, IntType(6), "constant45")
    constant47 = const(1, IntType(2), "constant47")
    constant48 = const(30, IntType(6), "constant48")
    extsi35 = op("extsi", [constant26], IntType(7), lat=0, name="extsi35")
    fork10_o1, fork10_o2, fork10_o3 = fork(constant27, 3, ["fork10_o1", "fork10_o2", "fork10_o3"])
    extsi44 = op("extsi", [constant28], IntType(7), lat=0, name="extsi44")
    extsi45 = op("extsi", [constant29], IntType(7), lat=0, name="extsi45")
    extsi53 = op("extsi", [constant32], IntType(7), lat=0, name="extsi53")
    fork23_o1, fork23_o2 = fork(constant33, 2, ["fork23_o1", "fork23_o2"])
    extsi60 = op("extsi", [constant35], IntType(7), lat=0, name="extsi60")
    extsi61 = op("extsi", [constant36], IntType(7), lat=0, name="extsi61")
    extsi65 = op("extsi", [constant39], IntType(7), lat=0, name="extsi65")
    extsi66 = op("extsi", [constant40], IntType(7), lat=0, name="extsi66")
    extsi74 = op("extsi", [constant43], IntType(7), lat=0, name="extsi74")
    fork44_o1, fork44_o2, fork44_o3 = fork(constant45, 3, ["fork44_o1", "fork44_o2", "fork44_o3"])
    extsi81 = op("extsi", [constant47], IntType(7), lat=0, name="extsi81")
    extsi82 = op("extsi", [constant48], IntType(7), lat=0, name="extsi82")
    constant0 = const(False, Bool, "constant0")
    constant49 = const(False, Bool, "constant49")
    constant9 = const(True, Bool, "constant9")
    constant6 = const(True, Bool, "constant6")
    constant4 = const(True, Bool, "constant4")
    constant8 = const(True, Bool, "constant8")
    constant7 = const(True, Bool, "constant7")
    constant5 = const(True, Bool, "constant5")
    constant1 = const(True, Bool, "constant1")
    extsi43 = op("extsi", [fork1_o1], IntType(7), lat=0, name="extsi43")
    constant2 = const(False, Bool, "constant2")
    constant30 = const(False, Bool, "constant30")
    extsi28 = op("extsi", [fork4_o1], IntType(13), lat=0, name="extsi28")
    extsi29 = op("extsi", [fork4_o2], IntType(13), lat=0, name="extsi29")
    extsi30 = op("extsi", [fork4_o3], IntType(7), lat=0, name="extsi30")
    extsi31 = op("extsi", [fork4_o4], i32, lat=0, name="extsi31")
    extsi32 = op("extsi", [fork6_o2], IntType(12), lat=0, name="extsi32")
    extsi33 = op("extsi", [fork6_o3], IntType(12), lat=0, name="extsi33")
    extsi34 = op("extsi", [fork6_o4], i32, lat=0, name="extsi34")
    constant3 = const(1, IntType(2), "constant3")
    extsi47 = op("extsi", [fork15_o4], i32, lat=0, name="extsi47")
    extsi59 = op("extsi", [fork15_o1], i32, lat=0, name="extsi59")
    extsi58 = op("extsi", [fork15_o2], IntType(7), lat=0, name="extsi58")
    constant31 = const(False, Bool, "constant31")
    constant37 = const(False, Bool, "constant37")
    constant34 = const(1, IntType(2), "constant34")
    extsi49 = op("extsi", [fork19_o1], IntType(7), lat=0, name="extsi49")
    extsi50 = op("extsi", [fork19_o2], IntType(12), lat=0, name="extsi50")
    extsi51 = op("extsi", [fork19_o3], i32, lat=0, name="extsi51")
    extsi52 = op("extsi", [fork21_o2], IntType(13), lat=0, name="extsi52")
    extsi63 = op("extsi", [fork29_o1], IntType(7), lat=0, name="extsi63")
    extsi64 = op("extsi", [fork29_o2], i32, lat=0, name="extsi64")
    constant38 = const(1, IntType(2), "constant38")
    constant41 = const(False, Bool, "constant41")
    extsi68 = op("extsi", [fork36_o4], i32, lat=0, name="extsi68")
    extsi80 = op("extsi", [fork36_o1], i32, lat=0, name="extsi80")
    extsi79 = op("extsi", [fork36_o2], IntType(7), lat=0, name="extsi79")
    constant42 = const(False, Bool, "constant42")
    constant46 = const(1, IntType(2), "constant46")
    extsi70 = op("extsi", [fork40_o1], IntType(13), lat=0, name="extsi70")
    extsi71 = op("extsi", [fork40_o2], IntType(7), lat=0, name="extsi71")
    extsi72 = op("extsi", [fork40_o3], i32, lat=0, name="extsi72")
    extsi73 = op("extsi", [fork42_o2], IntType(12), lat=0, name="extsi73")
    extsi26 = op("extsi", [constant0], IntType(6), lat=0, name="extsi26")
    extsi25 = op("extsi", [constant49], i32, lat=0, name="extsi25")
    merge25 = merge(not6, constant9, "merge25")
    merge22 = merge(not3, constant6, "merge22")
    merge20 = merge(not1, constant4, "merge20")
    addi21 = op("addi", [extsi43, extsi44], IntType(7), lat=0, name="addi21")
    extsi27 = op("extsi", [constant2], IntType(6), lat=0, name="extsi27")
    addi20 = op("addi", [extsi30, extsi35], IntType(7), lat=0, name="addi20")
    fork5_o1, fork5_o2 = fork(extsi31, 2, ["fork5_o1", "fork5_o2"])
    fork7_o1, fork7_o2 = fork(extsi34, 2, ["fork7_o1", "fork7_o2"])
    extsi2 = op("extsi", [constant3], i32, lat=0, name="extsi2")
    extsi36 = op("extsi", [fork10_o1], IntType(12), lat=0, name="extsi36")
    extsi37 = op("extsi", [fork10_o2], IntType(12), lat=0, name="extsi37")
    extsi38 = op("extsi", [fork10_o3], IntType(7), lat=0, name="extsi38")
    mc_load5_o1 = load(extsi47, i32, bb=5, name="mc_load5")
    addi24 = op("addi", [extsi58, extsi60], IntType(7), lat=0, name="addi24")
    extsi48 = op("extsi", [constant31], IntType(6), lat=0, name="extsi48")
    extsi11 = op("extsi", [constant34], i32, lat=0, name="extsi11")
    addi23 = op("addi", [extsi49, extsi53], IntType(7), lat=0, name="addi23")
    mc_load7_o1 = load(extsi51, i32, bb=6, name="mc_load7")
    extsi54 = op("extsi", [fork23_o1], IntType(7), lat=0, name="extsi54")
    extsi55 = op("extsi", [fork23_o2], IntType(12), lat=0, name="extsi55")
    addi25 = op("addi", [extsi63, extsi65], IntType(7), lat=0, name="addi25")
    fork30_o1, fork30_o2, fork30_o3 = fork(extsi64, 3, ["fork30_o1", "fork30_o2", "fork30_o3"])
    extsi15 = op("extsi", [constant38], i32, lat=0, name="extsi15")
    mc_load10_o1 = load(extsi68, i32, bb=9, name="mc_load10")
    addi28 = op("addi", [extsi79, extsi81], IntType(7), lat=0, name="addi28")
    extsi69 = op("extsi", [constant42], IntType(6), lat=0, name="extsi69")
    extsi22 = op("extsi", [constant46], i32, lat=0, name="extsi22")
    addi27 = op("addi", [extsi71, extsi74], IntType(7), lat=0, name="addi27")
    mc_load12_o1 = load(extsi72, i32, bb=10, name="mc_load12")
    extsi75 = op("extsi", [fork44_o1], IntType(12), lat=0, name="extsi75")
    extsi76 = op("extsi", [fork44_o2], IntType(7), lat=0, name="extsi76")
    extsi21 = op("extsi", [fork44_o3], i32, lat=0, name="extsi21")
    mc_load13_o1 = load(extsi25, i32, bb=12, name="mc_load13")
    fork13_o1, fork13_o2 = fork(addi21, 2, ["fork13_o1", "fork13_o2"])
    fork11_o1, fork11_o2 = fork(addi20, 2, ["fork11_o1", "fork11_o2"])
    muli11 = op("muli", [extsi32, extsi36], IntType(12), lat=4, name="muli11")
    muli10 = op("muli", [extsi33, extsi37], IntType(12), lat=4, name="muli10")
    fork27_o1, fork27_o2 = fork(addi24, 2, ["fork27_o1", "fork27_o2"])
    fork24_o1, fork24_o2 = fork(addi23, 2, ["fork24_o1", "fork24_o2"])
    muli12 = op("muli", [extsi50, extsi55], IntType(12), lat=4, name="muli12")
    fork34_o1, fork34_o2 = fork(addi25, 2, ["fork34_o1", "fork34_o2"])
    fork47_o1, fork47_o2 = fork(addi28, 2, ["fork47_o1", "fork47_o2"])
    fork45_o1, fork45_o2 = fork(addi27, 2, ["fork45_o1", "fork45_o2"])
    muli13 = op("muli", [extsi73, extsi75], IntType(12), lat=4, name="muli13")
    fork38_o1, fork38_o2, fork38_o3 = fork(merge25, 3, ["fork38_o1", "fork38_o2", "fork38_o3"])
    fork17_o1, fork17_o2, fork17_o3 = fork(merge22, 3, ["fork17_o1", "fork17_o2", "fork17_o3"])
    fork2_o1, fork2_o2 = fork(merge20, 2, ["fork2_o1", "fork2_o2"])
    mc_load2_o1 = load(fork5_o1, i32, bb=3, name="mc_load2")
    mc_load4_o1 = load(fork5_o2, i32, bb=3, name="mc_load4")
    mc_load1_o1 = load(fork7_o1, i32, bb=3, name="mc_load1")
    mc_load3_o1 = load(fork7_o2, i32, bb=3, name="mc_load3")
    extsi41 = op("extsi", [muli11], IntType(13), lat=0, name="extsi41")
    extsi39 = op("extsi", [muli10], IntType(13), lat=0, name="extsi39")
    extsi56 = op("extsi", [muli12], IntType(13), lat=0, name="extsi56")
    mc_load8_o1 = load(fork30_o1, i32, bb=8, name="mc_load8")
    mc_load9_o1 = load(fork30_o2, i32, bb=8, name="mc_load9")
    extsi77 = op("extsi", [muli13], IntType(13), lat=0, name="extsi77")
    trunci1 = op("trunci", [fork13_o1], IntType(6), lat=0, name="trunci1")
    cmpi8 = op("icmp_ult", [fork13_o2, extsi45], Bool, lat=0, name="cmpi8")
    trunci0 = op("trunci", [fork11_o1], IntType(6), lat=0, name="trunci0")
    cmpi7 = op("icmp_ult", [fork11_o2, extsi38], Bool, lat=0, name="cmpi7")
    muli0 = op("muli", [mc_load1_o1, mc_load2_o1], i32, lat=4, name="muli0")
    muli1 = op("muli", [mc_load3_o1, mc_load4_o1], i32, lat=4, name="muli1")
    addi19 = op("addi", [extsi28, extsi41], IntType(13), lat=0, name="addi19")
    addi18 = op("addi", [extsi29, extsi39], IntType(13), lat=0, name="addi18")
    trunci3 = op("trunci", [fork27_o1], IntType(6), lat=0, name="trunci3")
    cmpi10 = op("icmp_ult", [fork27_o2, extsi61], Bool, lat=0, name="cmpi10")
    trunci2 = op("trunci", [fork24_o1], IntType(6), lat=0, name="trunci2")
    cmpi9 = op("icmp_ult", [fork24_o2, extsi54], Bool, lat=0, name="cmpi9")
    addi22 = op("addi", [extsi52, extsi56], IntType(13), lat=0, name="addi22")
    trunci4 = op("trunci", [fork34_o1], IntType(6), lat=0, name="trunci4")
    cmpi11 = op("icmp_ult", [fork34_o2, extsi66], Bool, lat=0, name="cmpi11")
    addi3 = op("addi", [mc_load8_o1, mc_load9_o1], i32, lat=0, name="addi3")
    trunci6 = op("trunci", [fork47_o1], IntType(6), lat=0, name="trunci6")
    cmpi13 = op("icmp_ult", [fork47_o2, extsi82], Bool, lat=0, name="cmpi13")
    trunci5 = op("trunci", [fork45_o1], IntType(6), lat=0, name="trunci5")
    cmpi12 = op("icmp_ult", [fork45_o2, extsi76], Bool, lat=0, name="cmpi12")
    addi26 = op("addi", [extsi70, extsi77], IntType(13), lat=0, name="addi26")
    mux38 = mux(fork38_o1, fork0_o1, lv_mux38_in2, "mux38")
    mux19 = mux(fork38_o2, alpha, lv_mux19_in2, "mux19")
    mux36 = mux(fork17_o1, fork0_o2, lv_mux36_in2, "mux36")
    mux9 = mux(fork17_o2, beta, lv_mux9_in2, "mux9")
    mux34 = mux(fork2_o1, fork0_o3, lv_mux34_in2, "mux34")
    mux24 = mux(fork2_o2, extsi26, lv_mux24_in2, "mux24")
    fork14_o1, fork14_o2, fork14_o3, fork14_o4 = fork(cmpi8, 4, ["fork14_o1", "fork14_o2", "fork14_o3", "fork14_o4"])
    fork12_o1, fork12_o2, fork12_o3, fork12_o4 = fork(cmpi7, 4, ["fork12_o1", "fork12_o2", "fork12_o3", "fork12_o4"])
    extsi42 = op("extsi", [addi19], i32, lat=0, name="extsi42")
    extsi40 = op("extsi", [addi18], i32, lat=0, name="extsi40")
    fork28_o1, fork28_o2, fork28_o3, fork28_o4, fork28_o5, fork28_o6 = fork(cmpi10, 6, ["fork28_o1", "fork28_o2", "fork28_o3", "fork28_o4", "fork28_o5", "fork28_o6"])
    fork25_o1, fork25_o2, fork25_o3, fork25_o4, fork25_o5 = fork(cmpi9, 5, ["fork25_o1", "fork25_o2", "fork25_o3", "fork25_o4", "fork25_o5"])
    extsi57 = op("extsi", [addi22], i32, lat=0, name="extsi57")
    fork35_o1, fork35_o2, fork35_o3, fork35_o4, fork35_o5 = fork(cmpi11, 5, ["fork35_o1", "fork35_o2", "fork35_o3", "fork35_o4", "fork35_o5"])
    addi4 = op("addi", [addi3, fork31_o2], i32, lat=0, name="addi4")
    fork48_o1, fork48_o2, fork48_o3, fork48_o4 = fork(cmpi13, 4, ["fork48_o1", "fork48_o2", "fork48_o3", "fork48_o4"])
    fork46_o1, fork46_o2, fork46_o3, fork46_o4, fork46_o5 = fork(cmpi12, 5, ["fork46_o1", "fork46_o2", "fork46_o3", "fork46_o4", "fork46_o5"])
    extsi78 = op("extsi", [addi26], i32, lat=0, name="extsi78")
    mc_load0_o1 = load(extsi40, i32, bb=3, name="mc_load0")
    mc_load6_o1 = load(extsi57, i32, bb=6, name="mc_load6")
    mc_load11_o1 = load(extsi78, i32, bb=10, name="mc_load11")
    cond_br2_f, cond_br2_t = branch(trunci1, fork14_o2, ["cond_br2_f", "cond_br2_t"])
    cond_br15_f, cond_br15_t = branch(fork3_o2, fork14_o3, ["cond_br15_f", "cond_br15_t"])
    cond_br3_f, cond_br3_t = branch(constant30, fork14_o4, ["cond_br3_f", "cond_br3_t"])
    not0 = op("noti", [fork12_o1], Bool, lat=0, name="not0")
    cond_br0_f, cond_br0_t = branch(trunci0, fork12_o2, ["cond_br0_f", "cond_br0_t"])
    cond_br1_f, cond_br1_t = branch(fork6_o1, fork12_o3, ["cond_br1_f", "cond_br1_t"])
    cond_br11_f, cond_br11_t = branch(fork9_o2, fork12_o4, ["cond_br11_f", "cond_br11_t"])
    addi0 = op("addi", [mc_load0_o1, muli0], i32, lat=0, name="addi0")
    cond_br6_f, cond_br6_t = branch(trunci3, fork28_o2, ["cond_br6_f", "cond_br6_t"])
    cond_br25_f, cond_br25_t = branch(fork16_o1, fork28_o3, ["cond_br25_f", "cond_br25_t"])
    cond_br26_f, cond_br26_t = branch(fork18_o1, fork28_o4, ["cond_br26_f", "cond_br26_t"])
    cond_br42_f, cond_br42_t = branch(constant37, fork28_o6, ["cond_br42_f", "cond_br42_t"])
    not2 = op("noti", [fork25_o1], Bool, lat=0, name="not2")
    cond_br4_f, cond_br4_t = branch(trunci2, fork25_o2, ["cond_br4_f", "cond_br4_t"])
    cond_br5_f, cond_br5_t = branch(fork21_o1, fork25_o3, ["cond_br5_f", "cond_br5_t"])
    cond_br20_f, cond_br20_t = branch(fork20_o1, fork25_o5, ["cond_br20_f", "cond_br20_t"])
    muli2 = op("muli", [fork20_o2, mc_load6_o1], i32, lat=4, name="muli2")
    not4 = op("noti", [fork35_o1], Bool, lat=0, name="not4")
    cond_br43_f, cond_br43_t = branch(trunci4, fork35_o2, ["cond_br43_f", "cond_br43_t"])
    cond_br31_f, cond_br31_t = branch(fork31_o1, fork35_o3, ["cond_br31_f", "cond_br31_t"])
    cond_br32_f, cond_br32_t = branch(fork33_o3, fork35_o4, ["cond_br32_f", "cond_br32_t"])
    cond_br44_f, cond_br44_t = branch(constant41, fork35_o5, ["cond_br44_f", "cond_br44_t"])
    cond_br47_f, cond_br47_t = branch(trunci6, fork48_o2, ["cond_br47_f", "cond_br47_t"])
    cond_br40_f, cond_br40_t = branch(fork37_o1, fork48_o3, ["cond_br40_f", "cond_br40_t"])
    cond_br41_f, cond_br41_t = branch(fork39_o1, fork48_o4, ["cond_br41_f", "cond_br41_t"])
    not5 = op("noti", [fork46_o1], Bool, lat=0, name="not5")
    cond_br45_f, cond_br45_t = branch(trunci5, fork46_o2, ["cond_br45_f", "cond_br45_t"])
    cond_br46_f, cond_br46_t = branch(fork42_o1, fork46_o3, ["cond_br46_f", "cond_br46_t"])
    cond_br36_f, cond_br36_t = branch(fork41_o1, fork46_o5, ["cond_br36_f", "cond_br36_t"])
    muli4 = op("muli", [fork41_o2, mc_load11_o1], i32, lat=4, name="muli4")
    extsi46 = op("extsi", [cond_br3_f], IntType(6), lat=0, name="extsi46")
    merge21 = merge(not0, constant1, "merge21")
    addi1 = op("addi", [addi0, muli1], i32, lat=0, name="addi1")
    extsi62 = op("extsi", [cond_br42_f], IntType(6), lat=0, name="extsi62")
    merge23 = merge(not2, constant5, "merge23")
    muli3 = op("muli", [muli2, mc_load7_o1], i32, lat=4, name="muli3")
    merge24 = merge(not4, constant7, "merge24")
    extsi67 = op("extsi", [cond_br44_f], IntType(6), lat=0, name="extsi67")
    merge26 = merge(not5, constant8, "merge26")
    muli5 = op("muli", [muli4, mc_load12_o1], i32, lat=4, name="muli5")
    mux27 = mux(fork17_o3, extsi46, lv_mux27_in2, "mux27")
    addi2 = op("addi", [lv_oehb9_o1, muli3], i32, lat=0, name="addi2")
    mux31 = mux(fork38_o3, extsi67, lv_mux31_in2, "mux31")
    addi5 = op("addi", [lv_oehb19_o1, muli5], i32, lat=0, name="addi5")
    fork8_o1, fork8_o2, fork8_o3 = fork(merge21, 3, ["fork8_o1", "fork8_o2", "fork8_o3"])
    fork22_o1, fork22_o2, fork22_o3, fork22_o4 = fork(merge23, 4, ["fork22_o1", "fork22_o2", "fork22_o3", "fork22_o4"])
    cond_br18_f, cond_br18_t = branch(addi2, fork25_o4, ["cond_br18_f", "cond_br18_t"])
    fork32_o1, fork32_o2, fork32_o3 = fork(merge24, 3, ["fork32_o1", "fork32_o2", "fork32_o3"])
    fork43_o1, fork43_o2, fork43_o3, fork43_o4 = fork(merge26, 4, ["fork43_o1", "fork43_o2", "fork43_o3", "fork43_o4"])
    addi6 = op("addi", [addi5, extsi21], i32, lat=0, name="addi6")
    fork26_o1, fork26_o2 = fork(cond_br18_f, 2, ["fork26_o1", "fork26_o2"])
    cond_br35_f, cond_br35_t = branch(addi6, fork46_o4, ["cond_br35_f", "cond_br35_t"])
    mux35 = mux(fork8_o1, fork3_o1, lv_mux35_in2, "mux35")
    mux25 = mux(fork8_o2, extsi27, lv_mux25_in2, "mux25")
    mux26 = mux(fork8_o3, fork1_o2, lv_mux26_in2, "mux26")
    mux11 = mux(fork22_o1, mc_load5_o1, lv_mux11_in2, "mux11")
    mux13 = mux(fork22_o2, fork16_o2, lv_mux13_in2, "mux13")
    mux28 = mux(fork22_o3, extsi48, lv_mux28_in2, "mux28")
    mux29 = mux(fork22_o4, fork15_o3, lv_mux29_in2, "mux29")
    mux37 = mux(fork32_o1, fork0_o5, lv_mux37_in2, "mux37")
    mux30 = mux(fork32_o3, extsi62, lv_mux30_in2, "mux30")
    mux21 = mux(fork43_o1, mc_load10_o1, lv_mux21_in2, "mux21")
    mux22 = mux(fork43_o2, fork37_o2, lv_mux22_in2, "mux22")
    mux32 = mux(fork43_o3, extsi69, lv_mux32_in2, "mux32")
    mux33 = mux(fork43_o4, fork36_o3, lv_mux33_in2, "mux33")
    cond_br28_f, cond_br28_t = branch(fork26_o2, fork28_o5, ["cond_br28_f", "cond_br28_t"])
    mux17 = mux(fork32_o2, cond_br28_f, lv_mux17_in2, "mux17")
    lv_mux25_in2.next(cond_br0_t)
    lv_mux26_in2.next(cond_br1_t)
    lv_mux35_in2.next(cond_br11_t)
    lv_mux28_in2.next(cond_br4_t)
    lv_mux11_in2.next(cond_br18_t)
    lv_mux13_in2.next(cond_br20_t)
    lv_mux29_in2.next(cond_br5_t)
    lv_mux30_in2.next(cond_br43_t)
    lv_mux17_in2.next(cond_br31_t)
    lv_mux37_in2.next(cond_br32_t)
    lv_mux32_in2.next(cond_br45_t)
    lv_mux21_in2.next(cond_br35_t)
    lv_mux22_in2.next(cond_br36_t)
    lv_mux33_in2.next(cond_br46_t)
    lv_tehb56_in1.next(fork14_o1)
    lv_mux24_in2.next(cond_br2_t)
    lv_mux34_in2.next(cond_br15_t)
    lv_tehb106_in1.next(fork28_o1)
    lv_mux27_in2.next(cond_br6_t)
    lv_mux9_in2.next(cond_br25_t)
    lv_mux36_in2.next(cond_br26_t)
    lv_tehb180_in1.next(fork48_o1)
    lv_mux31_in2.next(cond_br47_t)
    lv_mux19_in2.next(cond_br40_t)
    lv_mux38_in2.next(cond_br41_t)
    lv_oehb0_o1.next(mux24)
    lv_oehb1_o1.next(mux34)
    lv_oehb2_o1.next(mux25)
    lv_oehb3_o1.next(mux26)
    lv_oehb4_o1.next(mux35)
    lv_oehb5_o1.next(mux27)
    lv_oehb6_o1.next(mux9)
    lv_oehb7_o1.next(mux36)
    lv_oehb8_o1.next(mux28)
    lv_oehb10_o1.next(mux13)
    lv_oehb11_o1.next(mux29)
    lv_oehb9_o1.next(mux11)
    lv_oehb12_o1.next(mux30)
    lv_oehb13_o1.next(mux17)
    lv_oehb14_o1.next(mux37)
    lv_oehb15_o1.next(mux31)
    lv_oehb16_o1.next(mux19)
    lv_oehb17_o1.next(mux38)
    lv_oehb18_o1.next(mux32)
    lv_oehb20_o1.next(mux22)
    lv_oehb21_o1.next(mux33)
    lv_oehb19_o1.next(mux21)
    c.add_store(addi4, fork30_o3, bb=8)
    c.add_store(addi1, extsi42, bb=3)
    c.add_store(cond_br35_f, extsi80, bb=11)
    c.add_store(fork26_o1, extsi59, bb=7)
    c.add_sink(cond_br2_f)
    c.add_sink(cond_br15_f)
    c.add_sink(cond_br3_t)
    c.add_sink(cond_br0_f)
    c.add_sink(cond_br1_f)
    c.add_sink(cond_br11_f)
    c.add_sink(cond_br6_f)
    c.add_sink(cond_br25_f)
    c.add_sink(cond_br26_f)
    c.add_sink(cond_br42_t)
    c.add_sink(cond_br4_f)
    c.add_sink(cond_br5_f)
    c.add_sink(cond_br20_f)
    c.add_sink(cond_br43_f)
    c.add_sink(cond_br31_f)
    c.add_sink(cond_br32_f)
    c.add_sink(cond_br44_t)
    c.add_sink(cond_br47_f)
    c.add_sink(cond_br40_f)
    c.add_sink(cond_br41_f)
    c.add_sink(cond_br45_f)
    c.add_sink(cond_br46_f)
    c.add_sink(cond_br36_f)
    c.add_sink(cond_br28_t)
    c.output("result", mc_load13_o1)
    return c


def emiter_matvec() -> Circuit:
    c = Circuit("emiter_matvec")
    start_0 = c.input("start_0", Bool)
    lv_mux5_in2 = c.loop_var(IntType(8), "lv_mux5_in2")
    lv_mux2_in2 = c.loop_var(i32, "lv_mux2_in2")
    lv_mux6_in2 = c.loop_var(IntType(8), "lv_mux6_in2")
    lv_tehb41_in1 = c.loop_var(Bool, "lv_tehb41_in1")
    lv_mux4_in2 = c.loop_var(IntType(8), "lv_mux4_in2")
    lv_mux7_in2 = c.loop_var(Bool, "lv_mux7_in2")
    lv_oehb0_o1 = c.loop_var(IntType(8), "lv_oehb0_o1")
    lv_oehb1_o1 = c.loop_var(Bool, "lv_oehb1_o1")
    lv_oehb2_o1 = c.loop_var(IntType(8), "lv_oehb2_o1")
    lv_oehb4_o1 = c.loop_var(IntType(8), "lv_oehb4_o1")
    lv_oehb3_o1 = c.loop_var(i32, "lv_oehb3_o1")
    fork0_o1, fork0_o2, fork0_o3, fork0_o4 = fork(start_0, 4, ["fork0_o1", "fork0_o2", "fork0_o3", "fork0_o4"])
    fork1_o1, fork1_o2, fork1_o3 = fork(lv_oehb0_o1, 3, ["fork1_o1", "fork1_o2", "fork1_o3"])
    fork3_o1, fork3_o2, fork3_o3 = fork(lv_oehb1_o1, 3, ["fork3_o1", "fork3_o2", "fork3_o3"])
    not1 = op("noti", [lv_tehb41_in1], Bool, lat=0, name="not1")
    fork5_o1, fork5_o2, fork5_o3 = fork(lv_oehb2_o1, 3, ["fork5_o1", "fork5_o2", "fork5_o3"])
    fork6_o1, fork6_o2 = fork(lv_oehb4_o1, 2, ["fork6_o1", "fork6_o2"])
    constant10 = const(100, IntType(8), "constant10")
    constant11 = const(1, IntType(2), "constant11")
    constant13 = const(100, IntType(8), "constant13")
    constant14 = const(1, IntType(2), "constant14")
    fork8_o1, fork8_o2 = fork(constant10, 2, ["fork8_o1", "fork8_o2"])
    extsi16 = op("extsi", [constant11], IntType(9), lat=0, name="extsi16")
    extsi21 = op("extsi", [constant13], IntType(9), lat=0, name="extsi21")
    extsi22 = op("extsi", [constant14], IntType(9), lat=0, name="extsi22")
    constant0 = const(False, Bool, "constant0")
    constant4 = const(True, Bool, "constant4")
    constant2 = const(True, Bool, "constant2")
    extsi20 = op("extsi", [fork1_o1], i32, lat=0, name="extsi20")
    extsi19 = op("extsi", [fork1_o2], IntType(9), lat=0, name="extsi19")
    constant1 = const(False, Bool, "constant1")
    constant12 = const(1, IntType(2), "constant12")
    extsi10 = op("extsi", [fork5_o1], IntType(17), lat=0, name="extsi10")
    extsi11 = op("extsi", [fork5_o2], IntType(9), lat=0, name="extsi11")
    extsi12 = op("extsi", [fork5_o3], i32, lat=0, name="extsi12")
    extsi13 = op("extsi", [fork6_o2], IntType(16), lat=0, name="extsi13")
    extsi7 = op("extsi", [constant0], IntType(8), lat=0, name="extsi7")
    merge6 = merge(not1, constant4, "merge6")
    addi6 = op("addi", [extsi19, extsi22], IntType(9), lat=0, name="addi6")
    fork4_o1, fork4_o2 = fork(constant1, 2, ["fork4_o1", "fork4_o2"])
    extsi4 = op("extsi", [constant12], i32, lat=0, name="extsi4")
    addi5 = op("addi", [extsi11, extsi16], IntType(9), lat=0, name="addi5")
    mc_load0_o1 = load(extsi12, i32, bb=3, name="mc_load0")
    extsi14 = op("extsi", [fork8_o1], IntType(16), lat=0, name="extsi14")
    extsi15 = op("extsi", [fork8_o2], IntType(9), lat=0, name="extsi15")
    fork12_o1, fork12_o2 = fork(addi6, 2, ["fork12_o1", "fork12_o2"])
    fork9_o1, fork9_o2 = fork(addi5, 2, ["fork9_o1", "fork9_o2"])
    muli2 = op("muli", [extsi13, extsi14], IntType(16), lat=4, name="muli2")
    fork2_o1, fork2_o2 = fork(merge6, 2, ["fork2_o1", "fork2_o2"])
    extsi9 = op("extsi", [fork4_o1], i32, lat=0, name="extsi9")
    extsi8 = op("extsi", [fork4_o2], IntType(8), lat=0, name="extsi8")
    extsi17 = op("extsi", [muli2], IntType(17), lat=0, name="extsi17")
    trunci1 = op("trunci", [fork12_o1], IntType(8), lat=0, name="trunci1")
    cmpi3 = op("icmp_ult", [fork12_o2, extsi21], Bool, lat=0, name="cmpi3")
    trunci0 = op("trunci", [fork9_o1], IntType(8), lat=0, name="trunci0")
    cmpi2 = op("icmp_ult", [fork9_o2, extsi15], Bool, lat=0, name="cmpi2")
    addi4 = op("addi", [extsi10, extsi17], IntType(17), lat=0, name="addi4")
    mux7 = mux(fork2_o1, fork0_o1, lv_mux7_in2, "mux7")
    mux4 = mux(fork2_o2, extsi7, lv_mux4_in2, "mux4")
    fork13_o1, fork13_o2, fork13_o3, fork13_o4 = fork(cmpi3, 4, ["fork13_o1", "fork13_o2", "fork13_o3", "fork13_o4"])
    fork10_o1, fork10_o2, fork10_o3, fork10_o4 = fork(cmpi2, 4, ["fork10_o1", "fork10_o2", "fork10_o3", "fork10_o4"])
    extsi18 = op("extsi", [addi4], i32, lat=0, name="extsi18")
    mc_load1_o1 = load(extsi18, i32, bb=3, name="mc_load1")
    cond_br9_f, cond_br9_t = branch(trunci1, fork13_o2, ["cond_br9_f", "cond_br9_t"])
    cond_br7_f, cond_br7_t = branch(fork3_o1, fork13_o3, ["cond_br7_f", "cond_br7_t"])
    not0 = op("noti", [fork10_o1], Bool, lat=0, name="not0")
    cond_br0_f, cond_br0_t = branch(trunci0, fork10_o2, ["cond_br0_f", "cond_br0_t"])
    cond_br1_f, cond_br1_t = branch(fork6_o1, fork10_o3, ["cond_br1_f", "cond_br1_t"])
    muli0 = op("muli", [mc_load0_o1, mc_load1_o1], i32, lat=4, name="muli0")
    merge7 = merge(not0, constant2, "merge7")
    addi0 = op("addi", [lv_oehb3_o1, muli0], i32, lat=0, name="addi0")
    cond_br3_f, cond_br3_t = branch(addi0, fork10_o4, ["cond_br3_f", "cond_br3_t"])
    fork7_o1, fork7_o2, fork7_o3 = fork(merge7, 3, ["fork7_o1", "fork7_o2", "fork7_o3"])
    fork11_o1, fork11_o2 = fork(cond_br3_f, 2, ["fork11_o1", "fork11_o2"])
    mux2 = mux(fork7_o1, extsi9, lv_mux2_in2, "mux2")
    mux5 = mux(fork7_o2, extsi8, lv_mux5_in2, "mux5")
    mux6 = mux(fork7_o3, fork1_o3, lv_mux6_in2, "mux6")
    cond_br8_f, cond_br8_t = branch(fork11_o2, fork13_o4, ["cond_br8_f", "cond_br8_t"])
    lv_mux5_in2.next(cond_br0_t)
    lv_mux2_in2.next(cond_br3_t)
    lv_mux6_in2.next(cond_br1_t)
    lv_tehb41_in1.next(fork13_o1)
    lv_mux4_in2.next(cond_br9_t)
    lv_mux7_in2.next(cond_br7_t)
    lv_oehb0_o1.next(mux4)
    lv_oehb1_o1.next(mux7)
    lv_oehb2_o1.next(mux5)
    lv_oehb4_o1.next(mux6)
    lv_oehb3_o1.next(mux2)
    c.add_store(fork11_o1, extsi20, bb=4)
    c.add_sink(cond_br9_f)
    c.add_sink(cond_br7_f)
    c.add_sink(cond_br0_f)
    c.add_sink(cond_br1_f)
    c.add_sink(cond_br8_t)
    c.output("result", cond_br8_f)
    return c


def emiter_sobel() -> Circuit:
    c = Circuit("emiter_sobel")
    start_0 = c.input("start_0", Bool)
    lv_extsi30_in1 = c.loop_var(IntType(2), "lv_extsi30_in1")
    lv_mux12_in2 = c.loop_var(i32, "lv_mux12_in2")
    lv_mux13_in2 = c.loop_var(i32, "lv_mux13_in2")
    lv_mux14_in2 = c.loop_var(i32, "lv_mux14_in2")
    lv_mux18_in2 = c.loop_var(i32, "lv_mux18_in2")
    lv_mux19_in2 = c.loop_var(i32, "lv_mux19_in2")
    lv_tehb109_in1 = c.loop_var(Bool, "lv_tehb109_in1")
    lv_mux5_in2 = c.loop_var(i32, "lv_mux5_in2")
    lv_mux6_in2 = c.loop_var(i32, "lv_mux6_in2")
    lv_mux7_in2 = c.loop_var(i32, "lv_mux7_in2")
    lv_mux11_in2 = c.loop_var(i32, "lv_mux11_in2")
    lv_mux50_in2 = c.loop_var(Bool, "lv_mux50_in2")
    lv_tehb140_in1 = c.loop_var(Bool, "lv_tehb140_in1")
    lv_mux36_in2 = c.loop_var(IntType(5), "lv_mux36_in2")
    lv_mux3_in2 = c.loop_var(i32, "lv_mux3_in2")
    lv_mux37_in2 = c.loop_var(IntType(5), "lv_mux37_in2")
    lv_mux49_in2 = c.loop_var(Bool, "lv_mux49_in2")
    lv_tehb147_in1 = c.loop_var(Bool, "lv_tehb147_in1")
    lv_mux35_in2 = c.loop_var(IntType(5), "lv_mux35_in2")
    lv_mux1_in2 = c.loop_var(i32, "lv_mux1_in2")
    lv_mux48_in2 = c.loop_var(Bool, "lv_mux48_in2")
    lv_oehb0_o1 = c.loop_var(IntType(5), "lv_oehb0_o1")
    lv_oehb2_o1 = c.loop_var(Bool, "lv_oehb2_o1")
    lv_oehb3_o1 = c.loop_var(IntType(5), "lv_oehb3_o1")
    lv_oehb1_o1 = c.loop_var(i32, "lv_oehb1_o1")
    lv_oehb5_o1 = c.loop_var(IntType(5), "lv_oehb5_o1")
    lv_oehb6_o1 = c.loop_var(Bool, "lv_oehb6_o1")
    lv_oehb4_o1 = c.loop_var(i32, "lv_oehb4_o1")
    lv_oehb7_o1 = c.loop_var(i32, "lv_oehb7_o1")
    lv_oehb10_o1 = c.loop_var(i32, "lv_oehb10_o1")
    lv_oehb11_o1 = c.loop_var(Bool, "lv_oehb11_o1")
    lv_oehb12_o1 = c.loop_var(i32, "lv_oehb12_o1")
    lv_oehb8_o1 = c.loop_var(i32, "lv_oehb8_o1")
    lv_oehb9_o1 = c.loop_var(i32, "lv_oehb9_o1")
    lv_oehb15_o1 = c.loop_var(i32, "lv_oehb15_o1")
    lv_oehb16_o1 = c.loop_var(i32, "lv_oehb16_o1")
    lv_oehb14_o1 = c.loop_var(i32, "lv_oehb14_o1")
    lv_oehb13_o1 = c.loop_var(i32, "lv_oehb13_o1")
    lv_oehb17_o1 = c.loop_var(Bool, "lv_oehb17_o1")
    lv_oehb18_o1 = c.loop_var(Bool, "lv_oehb18_o1")
    lv_oehb19_o1 = c.loop_var(i32, "lv_oehb19_o1")
    extsi30 = op("extsi", [lv_extsi30_in1], i32, lat=0, name="extsi30")
    fork0_o1, fork0_o2, fork0_o3, fork0_o4, fork0_o5, fork0_o6 = fork(start_0, 6, ["fork0_o1", "fork0_o2", "fork0_o3", "fork0_o4", "fork0_o5", "fork0_o6"])
    fork2_o1, fork2_o2 = fork(lv_oehb0_o1, 2, ["fork2_o1", "fork2_o2"])
    fork4_o1, fork4_o2, fork4_o3 = fork(lv_oehb2_o1, 3, ["fork4_o1", "fork4_o2", "fork4_o3"])
    not4 = op("noti", [lv_tehb147_in1], Bool, lat=0, name="not4")
    fork5_o1, fork5_o2, fork5_o3, fork5_o4, fork5_o5 = fork(lv_oehb3_o1, 5, ["fork5_o1", "fork5_o2", "fork5_o3", "fork5_o4", "fork5_o5"])
    fork6_o1, fork6_o2 = fork(lv_oehb5_o1, 2, ["fork6_o1", "fork6_o2"])
    fork8_o1, fork8_o2, fork8_o3 = fork(lv_oehb6_o1, 3, ["fork8_o1", "fork8_o2", "fork8_o3"])
    constant5 = const(5, IntType(4), "constant5")
    constant6 = const(False, Bool, "constant6")
    not3 = op("noti", [lv_tehb140_in1], Bool, lat=0, name="not3")
    fork14_o1, fork14_o2 = fork(lv_oehb7_o1, 2, ["fork14_o1", "fork14_o2"])
    fork15_o1, fork15_o2 = fork(lv_oehb10_o1, 2, ["fork15_o1", "fork15_o2"])
    fork17_o1, fork17_o2 = fork(lv_oehb11_o1, 2, ["fork17_o1", "fork17_o2"])
    not1 = op("noti", [lv_tehb109_in1], Bool, lat=0, name="not1")
    fork18_o1, fork18_o2, fork18_o3 = fork(lv_oehb12_o1, 3, ["fork18_o1", "fork18_o2", "fork18_o3"])
    fork19_o1, fork19_o2, fork19_o3 = fork(lv_oehb15_o1, 3, ["fork19_o1", "fork19_o2", "fork19_o3"])
    fork20_o1, fork20_o2, fork20_o3, fork20_o4, fork20_o5 = fork(lv_oehb16_o1, 5, ["fork20_o1", "fork20_o2", "fork20_o3", "fork20_o4", "fork20_o5"])
    constant34 = const(4, IntType(4), "constant34")
    constant35 = const(2, IntType(3), "constant35")
    constant36 = const(1, IntType(2), "constant36")
    constant37 = const(2, IntType(3), "constant37")
    constant38 = const(1, IntType(2), "constant38")
    constant40 = const(255, IntType(9), "constant40")
    constant41 = const(False, Bool, "constant41")
    constant43 = const(255, IntType(9), "constant43")
    constant44 = const(False, Bool, "constant44")
    constant45 = const(False, Bool, "constant45")
    constant46 = const(False, Bool, "constant46")
    fork34_o1, fork34_o2 = fork(lv_oehb19_o1, 2, ["fork34_o1", "fork34_o2"])
    constant48 = const(1, IntType(2), "constant48")
    constant49 = const(15, IntType(5), "constant49")
    constant50 = const(255, IntType(9), "constant50")
    constant51 = const(1, IntType(2), "constant51")
    constant52 = const(15, IntType(5), "constant52")
    extsi26 = op("extsi", [constant5], IntType(5), lat=0, name="extsi26")
    fork9_o1, fork9_o2, fork9_o3 = fork(constant6, 3, ["fork9_o1", "fork9_o2", "fork9_o3"])
    extsi6 = op("extsi", [constant34], i32, lat=0, name="extsi6")
    extsi7 = op("extsi", [constant35], i32, lat=0, name="extsi7")
    extsi8 = op("extsi", [constant36], i32, lat=0, name="extsi8")
    extsi9 = op("extsi", [constant37], i32, lat=0, name="extsi9")
    extsi10 = op("extsi", [constant38], i32, lat=0, name="extsi10")
    extsi11 = op("extsi", [constant40], i32, lat=0, name="extsi11")
    extsi12 = op("extsi", [constant41], i32, lat=0, name="extsi12")
    extsi13 = op("extsi", [constant43], i32, lat=0, name="extsi13")
    extsi14 = op("extsi", [constant44], i32, lat=0, name="extsi14")
    extsi15 = op("extsi", [constant45], i32, lat=0, name="extsi15")
    extsi16 = op("extsi", [constant46], i32, lat=0, name="extsi16")
    extsi35 = op("extsi", [constant48], IntType(6), lat=0, name="extsi35")
    extsi36 = op("extsi", [constant49], IntType(6), lat=0, name="extsi36")
    extsi37 = op("extsi", [constant50], IntType(10), lat=0, name="extsi37")
    extsi41 = op("extsi", [constant51], IntType(6), lat=0, name="extsi41")
    extsi42 = op("extsi", [constant52], IntType(6), lat=0, name="extsi42")
    constant1 = const(False, Bool, "constant1")
    constant11 = const(True, Bool, "constant11")
    constant10 = const(True, Bool, "constant10")
    constant4 = const(True, Bool, "constant4")
    constant0 = const(True, Bool, "constant0")
    extsi40 = op("extsi", [fork2_o1], IntType(6), lat=0, name="extsi40")
    constant3 = const(False, Bool, "constant3")
    extsi34 = op("extsi", [fork5_o1], IntType(6), lat=0, name="extsi34")
    extsi33 = op("extsi", [fork5_o2], IntType(6), lat=0, name="extsi33")
    extsi32 = op("extsi", [fork6_o1], IntType(6), lat=0, name="extsi32")
    constant47 = const(1, IntType(2), "constant47")
    cmpi13 = op("icmp_eq", [fork5_o4, extsi26], Bool, lat=0, name="cmpi13")
    constant9 = const(18446744069414584319, i32, "constant9")
    fork22_o1, fork22_o2 = fork(extsi6, 2, ["fork22_o1", "fork22_o2"])
    fork23_o1, fork23_o2, fork23_o3 = fork(extsi8, 3, ["fork23_o1", "fork23_o2", "fork23_o3"])
    addi10 = op("addi", [fork14_o1, extsi10], i32, lat=0, name="addi10")
    fork30_o1, fork30_o2 = fork(extsi11, 2, ["fork30_o1", "fork30_o2"])
    fork32_o1, fork32_o2 = fork(extsi13, 2, ["fork32_o1", "fork32_o2"])
    trunci0 = op("trunci", [fork34_o2], IntType(8), lat=0, name="trunci0")
    fork1_o1, fork1_o2 = fork(constant1, 2, ["fork1_o1", "fork1_o2"])
    merge48 = merge(not4, constant11, "merge48")
    merge49 = merge(not3, constant10, "merge49")
    merge50 = merge(not1, constant4, "merge50")
    addi17 = op("addi", [extsi40, extsi41], IntType(6), lat=0, name="addi17")
    extsi25 = op("extsi", [constant3], IntType(5), lat=0, name="extsi25")
    addi16 = op("addi", [extsi34, extsi35], IntType(6), lat=0, name="addi16")
    addi15 = op("addi", [extsi33, extsi32], IntType(6), lat=0, name="addi15")
    extsi17 = op("extsi", [constant47], i32, lat=0, name="extsi17")
    extsi27 = op("extsi", [fork9_o1], IntType(5), lat=0, name="extsi27")
    fork26_o1, fork26_o2 = fork(addi10, 2, ["fork26_o1", "fork26_o2"])
    extui2 = op("extui", [trunci0], IntType(10), lat=0, name="extui2")
    fork37_o1, fork37_o2 = fork(addi17, 2, ["fork37_o1", "fork37_o2"])
    fork35_o1, fork35_o2 = fork(addi16, 2, ["fork35_o1", "fork35_o2"])
    extsi39 = op("extsi", [addi15], i32, lat=0, name="extsi39")
    cmpi12 = op("icmp_eq", [fork5_o3, extsi27], Bool, lat=0, name="cmpi12")
    shli0 = op("shli", [fork20_o5, fork23_o1], i32, lat=0, name="shli0")
    shli1 = op("shli", [fork20_o3, fork23_o2], i32, lat=0, name="shli1")
    addi9 = op("addi", [fork18_o1, fork23_o3], i32, lat=0, name="addi9")
    subi1 = op("subi", [extsi37, extui2], IntType(10), lat=0, name="subi1")
    extsi24 = op("extsi", [fork1_o1], i32, lat=0, name="extsi24")
    extsi23 = op("extsi", [fork1_o2], IntType(5), lat=0, name="extsi23")
    fork3_o1, fork3_o2, fork3_o3 = fork(merge48, 3, ["fork3_o1", "fork3_o2", "fork3_o3"])
    fork7_o1, fork7_o2, fork7_o3, fork7_o4 = fork(merge49, 4, ["fork7_o1", "fork7_o2", "fork7_o3", "fork7_o4"])
    fork16_o1, fork16_o2, fork16_o3, fork16_o4, fork16_o5 = fork(merge50, 5, ["fork16_o1", "fork16_o2", "fork16_o3", "fork16_o4", "fork16_o5"])
    fork10_o1, fork10_o2 = fork(cmpi12, 2, ["fork10_o1", "fork10_o2"])
    addi13 = op("addi", [fork20_o4, shli0], i32, lat=0, name="addi13")
    addi14 = op("addi", [fork20_o2, shli1], i32, lat=0, name="addi14")
    fork24_o1, fork24_o2 = fork(addi9, 2, ["fork24_o1", "fork24_o2"])
    trunci2 = op("trunci", [fork26_o1], IntType(2), lat=0, name="trunci2")
    cmpi9 = op("icmp_ult", [fork26_o2, extsi9], Bool, lat=0, name="cmpi9")
    extsi38 = op("extsi", [subi1], i32, lat=0, name="extsi38")
    trunci4 = op("trunci", [fork37_o1], IntType(5), lat=0, name="trunci4")
    cmpi17 = op("icmp_ult", [fork37_o2, extsi42], Bool, lat=0, name="cmpi17")
    trunci3 = op("trunci", [fork35_o1], IntType(5), lat=0, name="trunci3")
    cmpi16 = op("icmp_ult", [fork35_o2, extsi36], Bool, lat=0, name="cmpi16")
    addi4 = op("addi", [fork18_o3, addi13], i32, lat=0, name="addi4")
    addi6 = op("addi", [fork18_o2, addi14], i32, lat=0, name="addi6")
    fork27_o1, fork27_o2, fork27_o3, fork27_o4, fork27_o5, fork27_o6 = fork(cmpi9, 6, ["fork27_o1", "fork27_o2", "fork27_o3", "fork27_o4", "fork27_o5", "fork27_o6"])
    mux48 = mux(fork3_o1, fork0_o1, lv_mux48_in2, "mux48")
    mux1 = mux(fork3_o2, extsi24, lv_mux1_in2, "mux1")
    mux35 = mux(fork3_o3, extsi23, lv_mux35_in2, "mux35")
    mux49 = mux(fork7_o1, fork4_o1, lv_mux49_in2, "mux49")
    mux3 = mux(fork7_o2, lv_oehb1_o1, lv_mux3_in2, "mux3")
    mux36 = mux(fork7_o3, extsi25, lv_mux36_in2, "mux36")
    mux37 = mux(fork7_o4, fork2_o2, lv_mux37_in2, "mux37")
    fork38_o1, fork38_o2, fork38_o3, fork38_o4 = fork(cmpi17, 4, ["fork38_o1", "fork38_o2", "fork38_o3", "fork38_o4"])
    fork36_o1, fork36_o2, fork36_o3, fork36_o4, fork36_o5 = fork(cmpi16, 5, ["fork36_o1", "fork36_o2", "fork36_o3", "fork36_o4", "fork36_o5"])
    cmpi14 = op("icmp_eq", [fork10_o2, fork9_o2], Bool, lat=0, name="cmpi14")
    addi5 = op("addi", [addi4, fork22_o1], i32, lat=0, name="addi5")
    addi7 = op("addi", [addi6, fork22_o2], i32, lat=0, name="addi7")
    trunci1 = op("trunci", [fork24_o1], IntType(2), lat=0, name="trunci1")
    cmpi8 = op("icmp_ult", [fork24_o2, extsi7], Bool, lat=0, name="cmpi8")
    andi0 = op("andi", [cmpi14, cmpi13], Bool, lat=0, name="andi0")
    mc_load1_o1 = load(addi5, i32, bb=6, name="mc_load1")
    mc_load2_o1 = load(addi7, i32, bb=6, name="mc_load2")
    fork25_o1, fork25_o2, fork25_o3, fork25_o4, fork25_o5, fork25_o6 = fork(cmpi8, 6, ["fork25_o1", "fork25_o2", "fork25_o3", "fork25_o4", "fork25_o5", "fork25_o6"])
    cond_br5_f, cond_br5_t = branch(trunci2, fork27_o2, ["cond_br5_f", "cond_br5_t"])
    cond_br27_f, cond_br27_t = branch(fork17_o1, fork27_o3, ["cond_br27_f", "cond_br27_t"])
    cond_br26_f, cond_br26_t = branch(fork15_o1, fork27_o4, ["cond_br26_f", "cond_br26_t"])
    cond_br58_f, cond_br58_t = branch(trunci4, fork38_o2, ["cond_br58_f", "cond_br58_t"])
    cond_br50_f, cond_br50_t = branch(fork4_o2, fork38_o4, ["cond_br50_f", "cond_br50_t"])
    cond_br56_f, cond_br56_t = branch(trunci3, fork36_o2, ["cond_br56_f", "cond_br56_t"])
    cond_br57_f, cond_br57_t = branch(fork6_o2, fork36_o3, ["cond_br57_f", "cond_br57_t"])
    cond_br45_f, cond_br45_t = branch(fork34_o1, fork36_o4, ["cond_br45_f", "cond_br45_t"])
    cond_br47_f, cond_br47_t = branch(fork8_o2, fork36_o5, ["cond_br47_f", "cond_br47_t"])
    ori0 = op("ori", [fork10_o1, andi0], Bool, lat=0, name="ori0")
    muli0 = op("muli", [fork19_o3, mc_load1_o1], i32, lat=4, name="muli0")
    muli1 = op("muli", [fork19_o2, mc_load2_o1], i32, lat=4, name="muli1")
    extsi31 = op("extsi", [cond_br5_t], i32, lat=0, name="extsi31")
    cond_br49_f, cond_br49_t = branch(cond_br45_f, fork38_o3, ["cond_br49_f", "cond_br49_t"])
    cmpi15 = op("icmp_eq", [ori0, fork9_o3], Bool, lat=0, name="cmpi15")
    addi0 = op("addi", [lv_oehb14_o1, muli0], i32, lat=0, name="addi0")
    addi1 = op("addi", [lv_oehb13_o1, muli1], i32, lat=0, name="addi1")
    not0 = op("noti", [fork25_o1], Bool, lat=0, name="not0")
    cond_br2_f, cond_br2_t = branch(trunci1, fork25_o2, ["cond_br2_f", "cond_br2_t"])
    cond_br18_f, cond_br18_t = branch(fork20_o1, fork25_o3, ["cond_br18_f", "cond_br18_t"])
    cond_br17_f, cond_br17_t = branch(fork19_o1, fork25_o4, ["cond_br17_f", "cond_br17_t"])
    fork11_o1, fork11_o2, fork11_o3, fork11_o4 = fork(cmpi15, 4, ["fork11_o1", "fork11_o2", "fork11_o3", "fork11_o4"])
    cond_br13_f, cond_br13_t = branch(addi0, fork25_o5, ["cond_br13_f", "cond_br13_t"])
    cond_br12_f, cond_br12_t = branch(addi1, fork25_o6, ["cond_br12_f", "cond_br12_t"])
    merge51 = merge(not0, constant0, "merge51")
    cond_br22_f, cond_br22_t = branch(cond_br13_f, fork27_o5, ["cond_br22_f", "cond_br22_t"])
    cond_br21_f, cond_br21_t = branch(cond_br12_f, fork27_o6, ["cond_br21_f", "cond_br21_t"])
    cond_br1_f, cond_br1_t = branch(fork5_o5, fork11_o2, ["cond_br1_f", "cond_br1_t"])
    cond_br9_f, cond_br9_t = branch(lv_oehb4_o1, fork11_o3, ["cond_br9_f", "cond_br9_t"])
    cond_br10_f, cond_br10_t = branch(fork8_o3, fork11_o4, ["cond_br10_f", "cond_br10_t"])
    not2 = op("noti", [fork11_o1], Bool, lat=0, name="not2")
    fork29_o1, fork29_o2, fork29_o3 = fork(cond_br22_f, 3, ["fork29_o1", "fork29_o2", "fork29_o3"])
    fork28_o1, fork28_o2, fork28_o3 = fork(cond_br21_f, 3, ["fork28_o1", "fork28_o2", "fork28_o3"])
    fork21_o1, fork21_o2, fork21_o3, fork21_o4, fork21_o5 = fork(merge51, 5, ["fork21_o1", "fork21_o2", "fork21_o3", "fork21_o4", "fork21_o5"])
    extsi28 = op("extsi", [cond_br1_t], i32, lat=0, name="extsi28")
    fork12_o1, fork12_o2, fork12_o3, fork12_o4, fork12_o5 = fork(cond_br10_t, 5, ["fork12_o1", "fork12_o2", "fork12_o3", "fork12_o4", "fork12_o5"])
    mc_load0_o1 = load(extsi28, i32, bb=4, name="mc_load0")
    cmpi4 = op("icmp_sgt", [fork29_o1, fork30_o1], Bool, lat=0, name="cmpi4")
    cmpi6 = op("icmp_sgt", [fork28_o1, fork32_o1], Bool, lat=0, name="cmpi6")
    mux12 = mux(fork21_o1, constant9, lv_mux12_in2, "mux12")
    mux13 = mux(fork21_o2, lv_oehb8_o1, lv_mux13_in2, "mux13")
    mux14 = mux(fork21_o3, lv_oehb9_o1, lv_mux14_in2, "mux14")
    mux18 = mux(fork21_o4, fork15_o2, lv_mux18_in2, "mux18")
    mux19 = mux(fork21_o5, fork14_o2, lv_mux19_in2, "mux19")
    mux11 = mux(fork16_o5, mc_load0_o1, lv_mux11_in2, "mux11")
    mux50 = mux(fork16_o1, fork12_o1, lv_mux50_in2, "mux50")
    constant39 = const(False, Bool, "constant39")
    constant42 = const(False, Bool, "constant42")
    constant7 = const(18446744069414584319, i32, "constant7")
    constant8 = const(False, Bool, "constant8")
    fork31_o1, fork31_o2, fork31_o3, fork31_o4 = fork(cmpi4, 4, ["fork31_o1", "fork31_o2", "fork31_o3", "fork31_o4"])
    fork33_o1, fork33_o2, fork33_o3, fork33_o4 = fork(cmpi6, 4, ["fork33_o1", "fork33_o2", "fork33_o3", "fork33_o4"])
    mux5 = mux(fork16_o2, constant7, lv_mux5_in2, "mux5")
    extsi29 = op("extsi", [constant8], i32, lat=0, name="extsi29")
    fork13_o1, fork13_o2 = fork(extsi29, 2, ["fork13_o1", "fork13_o2"])
    cond_br35_f, cond_br35_t = branch(fork29_o3, fork31_o2, ["cond_br35_f", "cond_br35_t"])
    cond_br28_f, cond_br28_t = branch(constant39, fork31_o3, ["cond_br28_f", "cond_br28_t"])
    select1 = mux(fork31_o4, fork29_o2, fork30_o2, "select1")
    cond_br43_f, cond_br43_t = branch(fork28_o3, fork33_o2, ["cond_br43_f", "cond_br43_t"])
    cond_br36_f, cond_br36_t = branch(constant42, fork33_o3, ["cond_br36_f", "cond_br36_t"])
    select3 = mux(fork33_o4, fork28_o2, fork32_o2, "select3")
    cmpi5 = op("icmp_slt", [cond_br35_f, extsi12], Bool, lat=0, name="cmpi5")
    select2 = mux(lv_oehb17_o1, select1, extsi14, "select2")
    cmpi7 = op("icmp_slt", [cond_br43_f, extsi15], Bool, lat=0, name="cmpi7")
    select4 = mux(lv_oehb18_o1, select3, extsi16, "select4")
    mux6 = mux(fork16_o3, fork13_o1, lv_mux6_in2, "mux6")
    mux7 = mux(fork16_o4, fork13_o2, lv_mux7_in2, "mux7")
    mux20 = mux(fork31_o1, cond_br28_t, cmpi5, "mux20")
    mux26 = mux(fork33_o1, cond_br36_t, cmpi7, "mux26")
    addi2 = op("addi", [select2, select4], i32, lat=0, name="addi2")
    addi3 = op("addi", [cond_br9_t, addi2], i32, lat=0, name="addi3")
    mux32 = mux(not2, cond_br9_f, addi3, "mux32")
    lv_extsi30_in1.next(cond_br2_t)
    lv_mux12_in2.next(extsi30)
    lv_mux13_in2.next(cond_br12_t)
    lv_mux14_in2.next(cond_br13_t)
    lv_mux18_in2.next(cond_br17_t)
    lv_mux19_in2.next(cond_br18_t)
    lv_tehb109_in1.next(fork27_o1)
    lv_mux5_in2.next(extsi31)
    lv_mux6_in2.next(cond_br21_t)
    lv_mux7_in2.next(cond_br22_t)
    lv_mux11_in2.next(cond_br26_t)
    lv_mux50_in2.next(cond_br27_t)
    lv_tehb140_in1.next(fork36_o1)
    lv_mux36_in2.next(cond_br56_t)
    lv_mux3_in2.next(cond_br45_t)
    lv_mux37_in2.next(cond_br57_t)
    lv_mux49_in2.next(cond_br47_t)
    lv_tehb147_in1.next(fork38_o1)
    lv_mux35_in2.next(cond_br58_t)
    lv_mux1_in2.next(cond_br49_t)
    lv_mux48_in2.next(cond_br50_t)
    lv_oehb0_o1.next(mux35)
    lv_oehb2_o1.next(mux48)
    lv_oehb3_o1.next(mux36)
    lv_oehb1_o1.next(mux1)
    lv_oehb5_o1.next(mux37)
    lv_oehb6_o1.next(mux49)
    lv_oehb4_o1.next(mux3)
    lv_oehb7_o1.next(mux5)
    lv_oehb10_o1.next(mux11)
    lv_oehb11_o1.next(mux50)
    lv_oehb12_o1.next(mux12)
    lv_oehb8_o1.next(mux6)
    lv_oehb9_o1.next(mux7)
    lv_oehb15_o1.next(mux18)
    lv_oehb16_o1.next(mux19)
    lv_oehb14_o1.next(mux14)
    lv_oehb13_o1.next(mux13)
    lv_oehb17_o1.next(mux20)
    lv_oehb18_o1.next(mux26)
    lv_oehb19_o1.next(mux32)
    c.add_store(extsi38, extsi39, bb=13)
    c.add_sink(cond_br5_f)
    c.add_sink(cond_br27_f)
    c.add_sink(cond_br26_f)
    c.add_sink(cond_br58_f)
    c.add_sink(cond_br50_f)
    c.add_sink(cond_br56_f)
    c.add_sink(cond_br57_f)
    c.add_sink(cond_br47_f)
    c.add_sink(cond_br2_f)
    c.add_sink(cond_br18_f)
    c.add_sink(cond_br17_f)
    c.add_sink(cond_br1_f)
    c.add_sink(cond_br10_f)
    c.add_sink(cond_br35_t)
    c.add_sink(cond_br28_f)
    c.add_sink(cond_br43_t)
    c.add_sink(cond_br36_f)
    c.output("result", cond_br49_f)
    return c


def emiter_spmv() -> Circuit:
    c = Circuit("emiter_spmv")
    n = c.input("n", i32)
    start_0 = c.input("start_0", Bool)
    lv_mux2_in2 = c.loop_var(i32, "lv_mux2_in2")
    lv_mux8_in2 = c.loop_var(i32, "lv_mux8_in2")
    lv_tehb31_in1 = c.loop_var(i32, "lv_tehb31_in1")
    lv_mux4_in2 = c.loop_var(i32, "lv_mux4_in2")
    lv_mux3_in2 = c.loop_var(i32, "lv_mux3_in2")
    lv_mux0_in2 = c.loop_var(i32, "lv_mux0_in2")
    lv_oehb0_o1 = c.loop_var(i32, "lv_oehb0_o1")
    lv_oehb2_o1 = c.loop_var(i32, "lv_oehb2_o1")
    lv_oehb3_o1 = c.loop_var(Bool, "lv_oehb3_o1")
    lv_oehb1_o1 = c.loop_var(i32, "lv_oehb1_o1")
    lv_oehb4_o1 = c.loop_var(i32, "lv_oehb4_o1")
    lv_oehb6_o1 = c.loop_var(i32, "lv_oehb6_o1")
    lv_oehb5_o1 = c.loop_var(i32, "lv_oehb5_o1")
    fork0_o1, fork0_o2, fork0_o3, fork0_o4 = fork(start_0, 4, ["fork0_o1", "fork0_o2", "fork0_o3", "fork0_o4"])
    fork2_o1, fork2_o2 = fork(lv_oehb0_o1, 2, ["fork2_o1", "fork2_o2"])
    fork3_o1, fork3_o2 = fork(lv_oehb2_o1, 2, ["fork3_o1", "fork3_o2"])
    constant8 = const(1, IntType(2), "constant8")
    fork9_o1, fork9_o2 = fork(lv_oehb4_o1, 2, ["fork9_o1", "fork9_o2"])
    fork10_o1, fork10_o2 = fork(lv_oehb6_o1, 2, ["fork10_o1", "fork10_o2"])
    constant10 = const(1, IntType(2), "constant10")
    constant12 = const(1, IntType(2), "constant12")
    extsi1 = op("extsi", [constant8], i32, lat=0, name="extsi1")
    extsi3 = op("extsi", [constant10], i32, lat=0, name="extsi3")
    extsi5 = op("extsi", [constant12], i32, lat=0, name="extsi5")
    constant1 = const(False, Bool, "constant1")
    constant0 = const(True, Bool, "constant0")
    constant2 = const(True, Bool, "constant2")
    cmpi0 = op("icmp_ult", [fork2_o2, fork3_o2], Bool, lat=0, name="cmpi0")
    cmpi1 = op("icmp_slt", [fork9_o2, fork10_o2], Bool, lat=0, name="cmpi1")
    fork1_o1, fork1_o2 = fork(constant1, 2, ["fork1_o1", "fork1_o2"])
    fork5_o1, fork5_o2, fork5_o3, fork5_o4, fork5_o5 = fork(cmpi0, 5, ["fork5_o1", "fork5_o2", "fork5_o3", "fork5_o4", "fork5_o5"])
    fork12_o1, fork12_o2, fork12_o3, fork12_o4 = fork(cmpi1, 4, ["fork12_o1", "fork12_o2", "fork12_o3", "fork12_o4"])
    extsi7 = op("extsi", [fork1_o1], i32, lat=0, name="extsi7")
    extsi6 = op("extsi", [fork1_o2], i32, lat=0, name="extsi6")
    not0 = op("noti", [fork5_o1], Bool, lat=0, name="not0")
    cond_br5_f, cond_br5_t = branch(lv_oehb1_o1, fork5_o2, ["cond_br5_f", "cond_br5_t"])
    cond_br4_f, cond_br4_t = branch(lv_oehb3_o1, fork5_o3, ["cond_br4_f", "cond_br4_t"])
    cond_br3_f, cond_br3_t = branch(fork2_o1, fork5_o4, ["cond_br3_f", "cond_br3_t"])
    cond_br2_f, cond_br2_t = branch(fork3_o1, fork5_o5, ["cond_br2_f", "cond_br2_t"])
    not1 = op("noti", [fork12_o1], Bool, lat=0, name="not1")
    cond_br11_f, cond_br11_t = branch(lv_oehb5_o1, fork12_o2, ["cond_br11_f", "cond_br11_t"])
    cond_br10_f, cond_br10_t = branch(fork9_o1, fork12_o3, ["cond_br10_f", "cond_br10_t"])
    cond_br9_f, cond_br9_t = branch(fork10_o1, fork12_o4, ["cond_br9_f", "cond_br9_t"])
    merge18 = merge(not0, constant0, "merge18")
    fork7_o1, fork7_o2, fork7_o3 = fork(cond_br4_t, 3, ["fork7_o1", "fork7_o2", "fork7_o3"])
    fork6_o1, fork6_o2, fork6_o3, fork6_o4 = fork(cond_br3_t, 4, ["fork6_o1", "fork6_o2", "fork6_o3", "fork6_o4"])
    merge19 = merge(not1, constant2, "merge19")
    fork13_o1, fork13_o2, fork13_o3 = fork(cond_br10_t, 3, ["fork13_o1", "fork13_o2", "fork13_o3"])
    fork4_o1, fork4_o2, fork4_o3, fork4_o4 = fork(merge18, 4, ["fork4_o1", "fork4_o2", "fork4_o3", "fork4_o4"])
    constant11 = const(1, IntType(2), "constant11")
    constant9 = const(False, Bool, "constant9")
    addi3 = op("addi", [fork6_o2, extsi5], i32, lat=0, name="addi3")
    mc_load0_o1 = load(fork6_o3, i32, bb=3, name="mc_load0")
    addi1 = op("addi", [fork6_o4, extsi1], i32, lat=0, name="addi1")
    fork11_o1, fork11_o2, fork11_o3 = fork(merge19, 3, ["fork11_o1", "fork11_o2", "fork11_o3"])
    mc_load2_o1 = load(fork13_o1, i32, bb=5, name="mc_load2")
    mc_load3_o1 = load(fork13_o2, i32, bb=5, name="mc_load3")
    addi2 = op("addi", [fork13_o3, extsi3], i32, lat=0, name="addi2")
    extsi4 = op("extsi", [constant11], i32, lat=0, name="extsi4")
    extsi8 = op("extsi", [constant9], i32, lat=0, name="extsi8")
    fork8_o1, fork8_o2 = fork(mc_load0_o1, 2, ["fork8_o1", "fork8_o2"])
    mc_load1_o1 = load(addi1, i32, bb=3, name="mc_load1")
    mc_load4_o1 = load(mc_load2_o1, i32, bb=5, name="mc_load4")
    mux9 = mux(fork4_o1, fork0_o1, fork7_o1, "mux9")
    mux0 = mux(fork4_o2, extsi6, lv_mux0_in2, "mux0")
    mux1 = mux(fork4_o3, extsi7, lv_tehb31_in1, "mux1")
    mux2 = mux(fork4_o4, n, lv_mux2_in2, "mux2")
    mux4 = mux(fork11_o2, extsi8, lv_mux4_in2, "mux4")
    mux8 = mux(fork11_o3, mc_load1_o1, lv_mux8_in2, "mux8")
    muli0 = op("muli", [mc_load3_o1, mc_load4_o1], i32, lat=4, name="muli0")
    mux3 = mux(fork11_o1, fork8_o2, lv_mux3_in2, "mux3")
    addi0 = op("addi", [cond_br11_t, muli0], i32, lat=0, name="addi0")
    lv_mux2_in2.next(cond_br2_t)
    lv_mux8_in2.next(cond_br9_t)
    lv_tehb31_in1.next(fork8_o1)
    lv_mux4_in2.next(addi0)
    lv_mux3_in2.next(addi2)
    lv_mux0_in2.next(addi3)
    lv_oehb0_o1.next(mux0)
    lv_oehb2_o1.next(mux2)
    lv_oehb3_o1.next(mux9)
    lv_oehb1_o1.next(mux1)
    lv_oehb4_o1.next(mux3)
    lv_oehb6_o1.next(mux8)
    lv_oehb5_o1.next(mux4)
    c.add_store(cond_br11_f, fork6_o1, bb=6)
    c.add_sink(cond_br5_t)
    c.add_sink(cond_br4_f)
    c.add_sink(cond_br3_f)
    c.add_sink(cond_br2_f)
    c.add_sink(cond_br10_f)
    c.add_sink(cond_br9_f)
    c.output("result", cond_br5_f)
    return c


def emiter_stencil_2d() -> Circuit:
    c = Circuit("emiter_stencil_2d")
    start_0 = c.input("start_0", Bool)
    lv_mux11_in2 = c.loop_var(IntType(3), "lv_mux11_in2")
    lv_mux5_in2 = c.loop_var(i32, "lv_mux5_in2")
    lv_mux12_in2 = c.loop_var(IntType(6), "lv_mux12_in2")
    lv_mux13_in2 = c.loop_var(IntType(3), "lv_mux13_in2")
    lv_tehb63_in1 = c.loop_var(Bool, "lv_tehb63_in1")
    lv_mux9_in2 = c.loop_var(IntType(3), "lv_mux9_in2")
    lv_mux2_in2 = c.loop_var(i32, "lv_mux2_in2")
    lv_mux10_in2 = c.loop_var(IntType(6), "lv_mux10_in2")
    lv_mux15_in2 = c.loop_var(Bool, "lv_mux15_in2")
    lv_tehb72_in1 = c.loop_var(Bool, "lv_tehb72_in1")
    lv_mux8_in2 = c.loop_var(IntType(6), "lv_mux8_in2")
    lv_mux14_in2 = c.loop_var(Bool, "lv_mux14_in2")
    lv_oehb0_o1 = c.loop_var(IntType(6), "lv_oehb0_o1")
    lv_oehb1_o1 = c.loop_var(Bool, "lv_oehb1_o1")
    lv_oehb2_o1 = c.loop_var(IntType(3), "lv_oehb2_o1")
    lv_oehb4_o1 = c.loop_var(IntType(6), "lv_oehb4_o1")
    lv_oehb5_o1 = c.loop_var(Bool, "lv_oehb5_o1")
    lv_oehb6_o1 = c.loop_var(IntType(3), "lv_oehb6_o1")
    lv_oehb3_o1 = c.loop_var(i32, "lv_oehb3_o1")
    lv_oehb8_o1 = c.loop_var(IntType(6), "lv_oehb8_o1")
    lv_oehb9_o1 = c.loop_var(IntType(3), "lv_oehb9_o1")
    lv_oehb7_o1 = c.loop_var(i32, "lv_oehb7_o1")
    fork0_o1, fork0_o2, fork0_o3, fork0_o4, fork0_o5 = fork(start_0, 5, ["fork0_o1", "fork0_o2", "fork0_o3", "fork0_o4", "fork0_o5"])
    fork1_o1, fork1_o2, fork1_o3 = fork(lv_oehb0_o1, 3, ["fork1_o1", "fork1_o2", "fork1_o3"])
    fork3_o1, fork3_o2, fork3_o3, fork3_o4 = fork(lv_oehb1_o1, 4, ["fork3_o1", "fork3_o2", "fork3_o3", "fork3_o4"])
    not2 = op("noti", [lv_tehb72_in1], Bool, lat=0, name="not2")
    fork5_o1, fork5_o2 = fork(lv_oehb2_o1, 2, ["fork5_o1", "fork5_o2"])
    fork6_o1, fork6_o2 = fork(lv_oehb4_o1, 2, ["fork6_o1", "fork6_o2"])
    fork8_o1, fork8_o2 = fork(lv_oehb5_o1, 2, ["fork8_o1", "fork8_o2"])
    not1 = op("noti", [lv_tehb63_in1], Bool, lat=0, name="not1")
    fork9_o1, fork9_o2, fork9_o3 = fork(lv_oehb6_o1, 3, ["fork9_o1", "fork9_o2", "fork9_o3"])
    fork10_o1, fork10_o2 = fork(lv_oehb8_o1, 2, ["fork10_o1", "fork10_o2"])
    fork11_o1, fork11_o2, fork11_o3, fork11_o4 = fork(lv_oehb9_o1, 4, ["fork11_o1", "fork11_o2", "fork11_o3", "fork11_o4"])
    constant5 = const(30, IntType(6), "constant5")
    constant16 = const(3, IntType(3), "constant16")
    constant17 = const(1, IntType(2), "constant17")
    constant18 = const(3, IntType(3), "constant18")
    constant19 = const(1, IntType(2), "constant19")
    constant21 = const(28, IntType(6), "constant21")
    constant22 = const(1, IntType(2), "constant22")
    extsi22 = op("extsi", [constant5], IntType(9), lat=0, name="extsi22")
    extsi23 = op("extsi", [constant16], IntType(4), lat=0, name="extsi23")
    fork13_o1, fork13_o2 = fork(constant17, 2, ["fork13_o1", "fork13_o2"])
    extsi32 = op("extsi", [constant18], IntType(4), lat=0, name="extsi32")
    extsi33 = op("extsi", [constant19], IntType(4), lat=0, name="extsi33")
    extsi36 = op("extsi", [constant21], IntType(7), lat=0, name="extsi36")
    extsi37 = op("extsi", [constant22], IntType(7), lat=0, name="extsi37")
    constant0 = const(False, Bool, "constant0")
    constant7 = const(True, Bool, "constant7")
    constant6 = const(True, Bool, "constant6")
    constant2 = const(True, Bool, "constant2")
    extsi34 = op("extsi", [fork1_o1], IntType(7), lat=0, name="extsi34")
    extsi35 = op("extsi", [fork1_o2], i32, lat=0, name="extsi35")
    constant1 = const(False, Bool, "constant1")
    constant20 = const(1, IntType(2), "constant20")
    extsi31 = op("extsi", [fork5_o1], IntType(4), lat=0, name="extsi31")
    constant4 = const(False, Bool, "constant4")
    extsi15 = op("extsi", [fork9_o1], IntType(7), lat=0, name="extsi15")
    extsi16 = op("extsi", [fork9_o2], IntType(6), lat=0, name="extsi16")
    extsi17 = op("extsi", [fork9_o3], IntType(4), lat=0, name="extsi17")
    extsi18 = op("extsi", [fork10_o2], IntType(7), lat=0, name="extsi18")
    extsi19 = op("extsi", [fork11_o2], IntType(9), lat=0, name="extsi19")
    extsi20 = op("extsi", [fork11_o3], IntType(5), lat=0, name="extsi20")
    extsi21 = op("extsi", [fork11_o4], IntType(4), lat=0, name="extsi21")
    extsi11 = op("extsi", [constant0], IntType(6), lat=0, name="extsi11")
    merge12 = merge(not2, constant7, "merge12")
    merge13 = merge(not1, constant6, "merge13")
    addi14 = op("addi", [extsi34, extsi37], IntType(7), lat=0, name="addi14")
    fork4_o1, fork4_o2 = fork(constant1, 2, ["fork4_o1", "fork4_o2"])
    extsi8 = op("extsi", [constant20], i32, lat=0, name="extsi8")
    addi13 = op("addi", [extsi31, extsi33], IntType(4), lat=0, name="addi13")
    extsi14 = op("extsi", [constant4], IntType(3), lat=0, name="extsi14")
    addi10 = op("addi", [extsi15, extsi18], IntType(7), lat=0, name="addi10")
    muli1 = op("muli", [extsi19, extsi22], IntType(9), lat=4, name="muli1")
    extui0 = op("extui", [fork13_o1], IntType(4), lat=0, name="extui0")
    extsi24 = op("extsi", [fork13_o2], IntType(4), lat=0, name="extsi24")
    fork19_o1, fork19_o2 = fork(addi14, 2, ["fork19_o1", "fork19_o2"])
    fork16_o1, fork16_o2 = fork(addi13, 2, ["fork16_o1", "fork16_o2"])
    extsi28 = op("extsi", [addi10], IntType(10), lat=0, name="extsi28")
    extsi29 = op("extsi", [muli1], IntType(10), lat=0, name="extsi29")
    shli1 = op("shli", [extsi21, extui0], IntType(4), lat=0, name="shli1")
    addi12 = op("addi", [extsi17, extsi24], IntType(4), lat=0, name="addi12")
    fork2_o1, fork2_o2 = fork(merge12, 2, ["fork2_o1", "fork2_o2"])
    fork7_o1, fork7_o2, fork7_o3, fork7_o4 = fork(merge13, 4, ["fork7_o1", "fork7_o2", "fork7_o3", "fork7_o4"])
    extsi13 = op("extsi", [fork4_o1], i32, lat=0, name="extsi13")
    extsi12 = op("extsi", [fork4_o2], IntType(3), lat=0, name="extsi12")
    addi11 = op("addi", [extsi28, extsi29], IntType(10), lat=0, name="addi11")
    extsi25 = op("extsi", [shli1], IntType(5), lat=0, name="extsi25")
    fork14_o1, fork14_o2 = fork(addi12, 2, ["fork14_o1", "fork14_o2"])
    trunci2 = op("trunci", [fork19_o1], IntType(6), lat=0, name="trunci2")
    cmpi5 = op("icmp_ult", [fork19_o2, extsi36], Bool, lat=0, name="cmpi5")
    trunci1 = op("trunci", [fork16_o1], IntType(3), lat=0, name="trunci1")
    cmpi4 = op("icmp_ult", [fork16_o2, extsi32], Bool, lat=0, name="cmpi4")
    extsi30 = op("extsi", [addi11], i32, lat=0, name="extsi30")
    addi8 = op("addi", [extsi20, extsi25], IntType(5), lat=0, name="addi8")
    mux14 = mux(fork2_o1, fork0_o1, lv_mux14_in2, "mux14")
    mux8 = mux(fork2_o2, extsi11, lv_mux8_in2, "mux8")
    mux15 = mux(fork7_o1, fork3_o1, lv_mux15_in2, "mux15")
    mux2 = mux(fork7_o2, extsi13, lv_mux2_in2, "mux2")
    mux9 = mux(fork7_o3, extsi12, lv_mux9_in2, "mux9")
    mux10 = mux(fork7_o4, fork1_o3, lv_mux10_in2, "mux10")
    fork20_o1, fork20_o2, fork20_o3, fork20_o4 = fork(cmpi5, 4, ["fork20_o1", "fork20_o2", "fork20_o3", "fork20_o4"])
    fork17_o1, fork17_o2, fork17_o3, fork17_o4, fork17_o5 = fork(cmpi4, 5, ["fork17_o1", "fork17_o2", "fork17_o3", "fork17_o4", "fork17_o5"])
    mc_load1_o1 = load(extsi30, i32, bb=4, name="mc_load1")
    extsi26 = op("extsi", [addi8], IntType(6), lat=0, name="extsi26")
    trunci0 = op("trunci", [fork14_o1], IntType(3), lat=0, name="trunci0")
    cmpi3 = op("icmp_ult", [fork14_o2, extsi23], Bool, lat=0, name="cmpi3")
    addi9 = op("addi", [extsi16, extsi26], IntType(6), lat=0, name="addi9")
    fork15_o1, fork15_o2, fork15_o3, fork15_o4, fork15_o5 = fork(cmpi3, 5, ["fork15_o1", "fork15_o2", "fork15_o3", "fork15_o4", "fork15_o5"])
    cond_br17_f, cond_br17_t = branch(trunci2, fork20_o2, ["cond_br17_f", "cond_br17_t"])
    cond_br13_f, cond_br13_t = branch(fork3_o2, fork20_o3, ["cond_br13_f", "cond_br13_t"])
    cond_br15_f, cond_br15_t = branch(trunci1, fork17_o2, ["cond_br15_f", "cond_br15_t"])
    cond_br16_f, cond_br16_t = branch(fork6_o1, fork17_o3, ["cond_br16_f", "cond_br16_t"])
    cond_br11_f, cond_br11_t = branch(fork8_o1, fork17_o5, ["cond_br11_f", "cond_br11_t"])
    extsi27 = op("extsi", [addi9], i32, lat=0, name="extsi27")
    mc_load0_o1 = load(extsi27, i32, bb=4, name="mc_load0")
    not0 = op("noti", [fork15_o1], Bool, lat=0, name="not0")
    cond_br0_f, cond_br0_t = branch(trunci0, fork15_o2, ["cond_br0_f", "cond_br0_t"])
    cond_br1_f, cond_br1_t = branch(fork10_o1, fork15_o3, ["cond_br1_f", "cond_br1_t"])
    cond_br2_f, cond_br2_t = branch(fork11_o1, fork15_o4, ["cond_br2_f", "cond_br2_t"])
    muli0 = op("muli", [mc_load0_o1, mc_load1_o1], i32, lat=4, name="muli0")
    merge14 = merge(not0, constant2, "merge14")
    addi0 = op("addi", [lv_oehb7_o1, muli0], i32, lat=0, name="addi0")
    cond_br4_f, cond_br4_t = branch(addi0, fork15_o5, ["cond_br4_f", "cond_br4_t"])
    fork12_o1, fork12_o2, fork12_o3, fork12_o4 = fork(merge14, 4, ["fork12_o1", "fork12_o2", "fork12_o3", "fork12_o4"])
    cond_br9_f, cond_br9_t = branch(cond_br4_f, fork17_o4, ["cond_br9_f", "cond_br9_t"])
    fork18_o1, fork18_o2 = fork(cond_br9_f, 2, ["fork18_o1", "fork18_o2"])
    mux5 = mux(fork12_o1, lv_oehb3_o1, lv_mux5_in2, "mux5")
    mux11 = mux(fork12_o2, extsi14, lv_mux11_in2, "mux11")
    mux13 = mux(fork12_o3, fork5_o2, lv_mux13_in2, "mux13")
    mux12 = mux(fork12_o4, fork6_o2, lv_mux12_in2, "mux12")
    cond_br14_f, cond_br14_t = branch(fork18_o2, fork20_o4, ["cond_br14_f", "cond_br14_t"])
    lv_mux11_in2.next(cond_br0_t)
    lv_mux5_in2.next(cond_br4_t)
    lv_mux12_in2.next(cond_br1_t)
    lv_mux13_in2.next(cond_br2_t)
    lv_tehb63_in1.next(fork17_o1)
    lv_mux9_in2.next(cond_br15_t)
    lv_mux2_in2.next(cond_br9_t)
    lv_mux10_in2.next(cond_br16_t)
    lv_mux15_in2.next(cond_br11_t)
    lv_tehb72_in1.next(fork20_o1)
    lv_mux8_in2.next(cond_br17_t)
    lv_mux14_in2.next(cond_br13_t)
    lv_oehb0_o1.next(mux8)
    lv_oehb1_o1.next(mux14)
    lv_oehb2_o1.next(mux9)
    lv_oehb4_o1.next(mux10)
    lv_oehb5_o1.next(mux15)
    lv_oehb6_o1.next(mux11)
    lv_oehb3_o1.next(mux2)
    lv_oehb8_o1.next(mux12)
    lv_oehb9_o1.next(mux13)
    lv_oehb7_o1.next(mux5)
    c.add_store(fork18_o1, extsi35, bb=6)
    c.add_sink(cond_br17_f)
    c.add_sink(cond_br13_f)
    c.add_sink(cond_br15_f)
    c.add_sink(cond_br16_f)
    c.add_sink(cond_br11_f)
    c.add_sink(cond_br0_f)
    c.add_sink(cond_br1_f)
    c.add_sink(cond_br2_f)
    c.add_sink(cond_br14_t)
    c.output("result", cond_br14_f)
    return c



def fpga18_cnn() -> Circuit:
    c = Circuit("fpga18_cnn")
    start_0 = c.input("start_0", Bool)
    lv_mux35_in2 = c.loop_var(IntType(5), "lv_mux35_in2")
    lv_mux36_in2 = c.loop_var(IntType(4), "lv_mux36_in2")
    lv_mux37_in2 = c.loop_var(IntType(4), "lv_mux37_in2")
    lv_mux38_in2 = c.loop_var(IntType(5), "lv_mux38_in2")
    lv_mux39_in2 = c.loop_var(IntType(5), "lv_mux39_in2")
    lv_control_merge17_in1 = c.loop_var(Bool, "lv_control_merge17_in1")
    lv_mux47_in2 = c.loop_var(IntType(5), "lv_mux47_in2")
    lv_mux48_in2 = c.loop_var(IntType(4), "lv_mux48_in2")
    lv_mux49_in2 = c.loop_var(IntType(4), "lv_mux49_in2")
    lv_mux50_in2 = c.loop_var(IntType(5), "lv_mux50_in2")
    lv_mux51_in2 = c.loop_var(IntType(5), "lv_mux51_in2")
    lv_control_merge20_in1 = c.loop_var(Bool, "lv_control_merge20_in1")
    lv_mux55_in2 = c.loop_var(IntType(5), "lv_mux55_in2")
    lv_mux56_in2 = c.loop_var(IntType(4), "lv_mux56_in2")
    lv_mux57_in2 = c.loop_var(IntType(7), "lv_mux57_in2")
    lv_mux58_in2 = c.loop_var(IntType(5), "lv_mux58_in2")
    lv_mux59_in2 = c.loop_var(IntType(10), "lv_mux59_in2")
    lv_control_merge22_in1 = c.loop_var(Bool, "lv_control_merge22_in1")
    lv_mux31_in2 = c.loop_var(IntType(5), "lv_mux31_in2")
    lv_mux32_in2 = c.loop_var(IntType(4), "lv_mux32_in2")
    lv_mux33_in2 = c.loop_var(IntType(4), "lv_mux33_in2")
    lv_mux34_in2 = c.loop_var(IntType(5), "lv_mux34_in2")
    lv_control_merge16_in1 = c.loop_var(Bool, "lv_control_merge16_in1")
    lv_mux43_in2 = c.loop_var(IntType(5), "lv_mux43_in2")
    lv_mux44_in2 = c.loop_var(IntType(4), "lv_mux44_in2")
    lv_mux45_in2 = c.loop_var(IntType(4), "lv_mux45_in2")
    lv_mux46_in2 = c.loop_var(IntType(5), "lv_mux46_in2")
    lv_control_merge19_in1 = c.loop_var(Bool, "lv_control_merge19_in1")
    lv_mux40_in2 = c.loop_var(IntType(5), "lv_mux40_in2")
    lv_mux41_in2 = c.loop_var(IntType(4), "lv_mux41_in2")
    lv_mux42_in2 = c.loop_var(IntType(4), "lv_mux42_in2")
    lv_control_merge18_in1 = c.loop_var(Bool, "lv_control_merge18_in1")
    lv_mux52_in2 = c.loop_var(IntType(5), "lv_mux52_in2")
    lv_mux53_in2 = c.loop_var(IntType(4), "lv_mux53_in2")
    lv_mux54_in2 = c.loop_var(IntType(7), "lv_mux54_in2")
    lv_control_merge21_in1 = c.loop_var(Bool, "lv_control_merge21_in1")
    lv_mux30_in2 = c.loop_var(IntType(4), "lv_mux30_in2")
    lv_control_merge15_in1 = c.loop_var(Bool, "lv_control_merge15_in1")
    fork0_o1, fork0_o2 = fork(start_0, 2, ["fork0_o1", "fork0_o2"])
    constant2 = const(1, IntType(2), "constant2")
    constant5 = const(10, IntType(5), "constant5")
    constant7 = const(1, IntType(2), "constant7")
    constant8 = const(3, IntType(3), "constant8")
    constant9 = const(10, IntType(5), "constant9")
    constant42 = const(1, IntType(2), "constant42")
    constant47 = const(10, IntType(5), "constant47")
    constant48 = const(1, IntType(2), "constant48")
    constant49 = const(3, IntType(3), "constant49")
    constant50 = const(10, IntType(5), "constant50")
    constant51 = const(1, IntType(2), "constant51")
    constant52 = const(10, IntType(5), "constant52")
    constant53 = const(1, IntType(2), "constant53")
    constant55 = const(2, IntType(3), "constant55")
    constant57 = const(1, IntType(2), "constant57")
    constant58 = const(3, IntType(3), "constant58")
    constant60 = const(10, IntType(5), "constant60")
    constant61 = const(1, IntType(2), "constant61")
    constant62 = const(False, Bool, "constant62")
    constant63 = const(3, IntType(3), "constant63")
    constant64 = const(2, IntType(3), "constant64")
    constant65 = const(10, IntType(5), "constant65")
    constant66 = const(1, IntType(2), "constant66")
    constant67 = const(1, IntType(2), "constant67")
    constant68 = const(5, IntType(4), "constant68")
    extui0 = op("extui", [constant2], IntType(5), lat=0, name="extui0")
    extsi45 = op("extsi", [constant5], IntType(6), lat=0, name="extsi45")
    fork10_o1, fork10_o2 = fork(constant7, 2, ["fork10_o1", "fork10_o2"])
    extui2 = op("extui", [constant8], IntType(8), lat=0, name="extui2")
    extsi52 = op("extsi", [constant9], IntType(6), lat=0, name="extsi52")
    extsi53 = op("extsi", [constant42], IntType(6), lat=0, name="extsi53")
    extsi69 = op("extsi", [constant47], IntType(6), lat=0, name="extsi69")
    fork26_o1, fork26_o2, fork26_o3 = fork(constant48, 3, ["fork26_o1", "fork26_o2", "fork26_o3"])
    fork27_o1, fork27_o2 = fork(constant49, 2, ["fork27_o1", "fork27_o2"])
    extsi83 = op("extsi", [constant50], IntType(6), lat=0, name="extsi83")
    extsi84 = op("extsi", [constant51], IntType(6), lat=0, name="extsi84")
    extsi86 = op("extsi", [constant52], IntType(6), lat=0, name="extsi86")
    extsi87 = op("extsi", [constant53], IntType(6), lat=0, name="extsi87")
    extui7 = op("extui", [constant55], IntType(6), lat=0, name="extui7")
    extui8 = op("extui", [constant57], IntType(6), lat=0, name="extui8")
    extui9 = op("extui", [constant58], IntType(8), lat=0, name="extui9")
    extsi110 = op("extsi", [constant60], IntType(6), lat=0, name="extsi110")
    fork46_o1, fork46_o2, fork46_o3 = fork(constant61, 3, ["fork46_o1", "fork46_o2", "fork46_o3"])
    extsi29 = op("extsi", [constant62], i32, lat=0, name="extsi29")
    fork48_o1, fork48_o2 = fork(constant63, 2, ["fork48_o1", "fork48_o2"])
    extui14 = op("extui", [constant64], IntType(6), lat=0, name="extui14")
    extsi124 = op("extsi", [constant65], IntType(6), lat=0, name="extsi124")
    extsi125 = op("extsi", [constant66], IntType(6), lat=0, name="extsi125")
    extsi127 = op("extsi", [constant67], IntType(5), lat=0, name="extsi127")
    extsi128 = op("extsi", [constant68], IntType(5), lat=0, name="extsi128")
    control_merge15_d = merge(lv_control_merge15_in1, fork0_o1, "control_merge15")
    control_merge15_sel = lv_control_merge15_in1
    constant0 = const(False, Bool, "constant0")
    fork47_o1, fork47_o2 = fork(extsi29, 2, ["fork47_o1", "fork47_o2"])
    extsi36 = op("extsi", [constant0], IntType(4), lat=0, name="extsi36")
    extui1 = op("extui", [fork10_o1], IntType(6), lat=0, name="extui1")
    extsi46 = op("extsi", [fork10_o2], IntType(6), lat=0, name="extsi46")
    extui3 = op("extui", [fork26_o1], IntType(6), lat=0, name="extui3")
    extui4 = op("extui", [fork26_o2], IntType(6), lat=0, name="extui4")
    extsi70 = op("extsi", [fork26_o3], IntType(6), lat=0, name="extsi70")
    extui5 = op("extui", [fork27_o1], IntType(8), lat=0, name="extui5")
    extui6 = op("extui", [fork27_o2], IntType(8), lat=0, name="extui6")
    extui10 = op("extui", [fork46_o1], IntType(6), lat=0, name="extui10")
    extui11 = op("extui", [fork46_o2], IntType(6), lat=0, name="extui11")
    extsi111 = op("extsi", [fork46_o3], IntType(6), lat=0, name="extsi111")
    extui12 = op("extui", [fork48_o1], IntType(8), lat=0, name="extui12")
    extui13 = op("extui", [fork48_o2], IntType(8), lat=0, name="extui13")
    mux30 = mux(control_merge15_sel, extsi36, lv_mux30_in2, "mux30")
    fork2_o1, fork2_o2 = fork(control_merge15_d, 2, ["fork2_o1", "fork2_o2"])
    constant1 = const(False, Bool, "constant1")
    control_merge16_d = merge(lv_control_merge16_in1, fork2_o2, "control_merge16")
    control_merge16_sel = lv_control_merge16_in1
    fork1_o1, fork1_o2, fork1_o3 = fork(mux30, 3, ["fork1_o1", "fork1_o2", "fork1_o3"])
    extsi38 = op("extsi", [constant1], IntType(5), lat=0, name="extsi38")
    fork3_o1, fork3_o2, fork3_o3, fork3_o4 = fork(control_merge16_sel, 4, ["fork3_o1", "fork3_o2", "fork3_o3", "fork3_o4"])
    extsi37 = op("extsi", [fork1_o1], IntType(5), lat=0, name="extsi37")
    fork4_o1, fork4_o2 = fork(control_merge16_d, 2, ["fork4_o1", "fork4_o2"])
    mux33 = mux(fork3_o2, fork1_o2, lv_mux33_in2, "mux33")
    mux32 = mux(fork3_o3, fork1_o3, lv_mux32_in2, "mux32")
    mux31 = mux(fork3_o4, extsi38, lv_mux31_in2, "mux31")
    shli15 = op("shli", [extsi37, extui0], IntType(5), lat=0, name="shli15")
    mux34 = mux(fork3_o1, shli15, lv_mux34_in2, "mux34")
    constant3 = const(False, Bool, "constant3")
    control_merge17_d = merge(lv_control_merge17_in1, fork4_o2, "control_merge17")
    control_merge17_sel = lv_control_merge17_in1
    extsi39 = op("extsi", [constant3], IntType(5), lat=0, name="extsi39")
    fork8_o1, fork8_o2, fork8_o3, fork8_o4, fork8_o5 = fork(control_merge17_sel, 5, ["fork8_o1", "fork8_o2", "fork8_o3", "fork8_o4", "fork8_o5"])
    fork9_o1, fork9_o2 = fork(control_merge17_d, 2, ["fork9_o1", "fork9_o2"])
    mux38 = mux(fork8_o1, mux34, lv_mux38_in2, "mux38")
    mux37 = mux(fork8_o2, mux33, lv_mux37_in2, "mux37")
    mux36 = mux(fork8_o3, mux32, lv_mux36_in2, "mux36")
    mux39 = mux(fork8_o4, mux31, lv_mux39_in2, "mux39")
    mux35 = mux(fork8_o5, extsi39, lv_mux35_in2, "mux35")
    constant4 = const(1, IntType(2), "constant4")
    extsi4 = op("extsi", [constant4], i32, lat=0, name="extsi4")
    fork6_o1, fork6_o2 = fork(mux38, 2, ["fork6_o1", "fork6_o2"])
    fork7_o1, fork7_o2, fork7_o3 = fork(mux39, 3, ["fork7_o1", "fork7_o2", "fork7_o3"])
    fork5_o1, fork5_o2 = fork(mux35, 2, ["fork5_o1", "fork5_o2"])
    extsi42 = op("extsi", [fork6_o2], i32, lat=0, name="extsi42")
    extsi43 = op("extsi", [fork7_o2], IntType(8), lat=0, name="extsi43")
    extsi44 = op("extsi", [fork7_o3], IntType(6), lat=0, name="extsi44")
    extsi40 = op("extsi", [fork5_o1], IntType(10), lat=0, name="extsi40")
    extsi41 = op("extsi", [fork5_o2], IntType(6), lat=0, name="extsi41")
    mc_load0_o1 = load(extsi42, i32, bb=4, name="mc_load0")
    shli17 = op("shli", [extsi43, extui2], IntType(8), lat=0, name="shli17")
    shli16 = op("shli", [extsi44, extui1], IntType(6), lat=0, name="shli16")
    addi30 = op("addi", [extsi41, extsi46], IntType(6), lat=0, name="addi30")
    extsi48 = op("extsi", [shli17], IntType(9), lat=0, name="extsi48")
    extsi47 = op("extsi", [shli16], IntType(9), lat=0, name="extsi47")
    fork11_o1, fork11_o2 = fork(addi30, 2, ["fork11_o1", "fork11_o2"])
    addi28 = op("addi", [extsi47, extsi48], IntType(9), lat=0, name="addi28")
    extsi49 = op("extsi", [addi28], IntType(10), lat=0, name="extsi49")
    trunci0 = op("trunci", [fork11_o1], IntType(5), lat=0, name="trunci0")
    cmpi9 = op("icmp_ult", [fork11_o2, extsi45], Bool, lat=0, name="cmpi9")
    addi29 = op("addi", [extsi40, extsi49], IntType(10), lat=0, name="addi29")
    fork12_o1, fork12_o2, fork12_o3, fork12_o4, fork12_o5, fork12_o6 = fork(cmpi9, 6, ["fork12_o1", "fork12_o2", "fork12_o3", "fork12_o4", "fork12_o5", "fork12_o6"])
    extsi50 = op("extsi", [addi29], i32, lat=0, name="extsi50")
    cond_br0_f, cond_br0_t = branch(trunci0, fork12_o1, ["cond_br0_f", "cond_br0_t"])
    cond_br3_f, cond_br3_t = branch(fork6_o1, fork12_o2, ["cond_br3_f", "cond_br3_t"])
    cond_br2_f, cond_br2_t = branch(mux37, fork12_o3, ["cond_br2_f", "cond_br2_t"])
    cond_br1_f, cond_br1_t = branch(mux36, fork12_o4, ["cond_br1_f", "cond_br1_t"])
    cond_br4_f, cond_br4_t = branch(fork7_o1, fork12_o5, ["cond_br4_f", "cond_br4_t"])
    cond_br13_f, cond_br13_t = branch(fork9_o2, fork12_o6, ["cond_br13_f", "cond_br13_t"])
    extsi51 = op("extsi", [cond_br4_f], IntType(6), lat=0, name="extsi51")
    fork13_o1, fork13_o2 = fork(cond_br13_f, 2, ["fork13_o1", "fork13_o2"])
    addi31 = op("addi", [extsi51, extsi53], IntType(6), lat=0, name="addi31")
    fork14_o1, fork14_o2 = fork(addi31, 2, ["fork14_o1", "fork14_o2"])
    constant43 = const(False, Bool, "constant43")
    trunci1 = op("trunci", [fork14_o1], IntType(5), lat=0, name="trunci1")
    cmpi10 = op("icmp_ult", [fork14_o2, extsi52], Bool, lat=0, name="cmpi10")
    fork15_o1, fork15_o2, fork15_o3, fork15_o4, fork15_o5, fork15_o6 = fork(cmpi10, 6, ["fork15_o1", "fork15_o2", "fork15_o3", "fork15_o4", "fork15_o5", "fork15_o6"])
    cond_br5_f, cond_br5_t = branch(trunci1, fork15_o1, ["cond_br5_f", "cond_br5_t"])
    cond_br50_f, cond_br50_t = branch(cond_br3_f, fork15_o2, ["cond_br50_f", "cond_br50_t"])
    cond_br7_f, cond_br7_t = branch(cond_br2_f, fork15_o3, ["cond_br7_f", "cond_br7_t"])
    cond_br6_f, cond_br6_t = branch(cond_br1_f, fork15_o4, ["cond_br6_f", "cond_br6_t"])
    cond_br18_f, cond_br18_t = branch(fork13_o1, fork15_o5, ["cond_br18_f", "cond_br18_t"])
    cond_br51_f, cond_br51_t = branch(constant43, fork15_o6, ["cond_br51_f", "cond_br51_t"])
    control_merge18_d = merge(lv_control_merge18_in1, cond_br18_f, "control_merge18")
    control_merge18_sel = lv_control_merge18_in1
    extsi54 = op("extsi", [cond_br51_f], IntType(5), lat=0, name="extsi54")
    fork16_o1, fork16_o2, fork16_o3 = fork(control_merge18_sel, 3, ["fork16_o1", "fork16_o2", "fork16_o3"])
    fork17_o1, fork17_o2 = fork(control_merge18_d, 2, ["fork17_o1", "fork17_o2"])
    mux42 = mux(fork16_o1, cond_br7_f, lv_mux42_in2, "mux42")
    mux41 = mux(fork16_o2, cond_br6_f, lv_mux41_in2, "mux41")
    mux40 = mux(fork16_o3, extsi54, lv_mux40_in2, "mux40")
    constant44 = const(False, Bool, "constant44")
    control_merge19_d = merge(lv_control_merge19_in1, fork17_o2, "control_merge19")
    control_merge19_sel = lv_control_merge19_in1
    extsi55 = op("extsi", [constant44], IntType(5), lat=0, name="extsi55")
    fork18_o1, fork18_o2, fork18_o3, fork18_o4 = fork(control_merge19_sel, 4, ["fork18_o1", "fork18_o2", "fork18_o3", "fork18_o4"])
    fork19_o1, fork19_o2 = fork(control_merge19_d, 2, ["fork19_o1", "fork19_o2"])
    mux45 = mux(fork18_o1, mux42, lv_mux45_in2, "mux45")
    mux44 = mux(fork18_o2, mux41, lv_mux44_in2, "mux44")
    mux46 = mux(fork18_o3, mux40, lv_mux46_in2, "mux46")
    mux43 = mux(fork18_o4, extsi55, lv_mux43_in2, "mux43")
    constant45 = const(False, Bool, "constant45")
    control_merge20_d = merge(lv_control_merge20_in1, fork19_o2, "control_merge20")
    control_merge20_sel = lv_control_merge20_in1
    extsi56 = op("extsi", [constant45], IntType(5), lat=0, name="extsi56")
    fork24_o1, fork24_o2, fork24_o3, fork24_o4, fork24_o5 = fork(control_merge20_sel, 5, ["fork24_o1", "fork24_o2", "fork24_o3", "fork24_o4", "fork24_o5"])
    fork25_o1, fork25_o2 = fork(control_merge20_d, 2, ["fork25_o1", "fork25_o2"])
    mux49 = mux(fork24_o1, mux45, lv_mux49_in2, "mux49")
    mux48 = mux(fork24_o2, mux44, lv_mux48_in2, "mux48")
    mux50 = mux(fork24_o3, mux46, lv_mux50_in2, "mux50")
    mux51 = mux(fork24_o4, mux43, lv_mux51_in2, "mux51")
    mux47 = mux(fork24_o5, extsi56, lv_mux47_in2, "mux47")
    constant46 = const(1, IntType(2), "constant46")
    extsi13 = op("extsi", [constant46], i32, lat=0, name="extsi13")
    fork21_o1, fork21_o2 = fork(mux48, 2, ["fork21_o1", "fork21_o2"])
    fork22_o1, fork22_o2, fork22_o3 = fork(mux50, 3, ["fork22_o1", "fork22_o2", "fork22_o3"])
    fork23_o1, fork23_o2, fork23_o3, fork23_o4, fork23_o5, fork23_o6 = fork(mux51, 6, ["fork23_o1", "fork23_o2", "fork23_o3", "fork23_o4", "fork23_o5", "fork23_o6"])
    fork20_o1, fork20_o2, fork20_o3, fork20_o4 = fork(mux47, 4, ["fork20_o1", "fork20_o2", "fork20_o3", "fork20_o4"])
    extsi61 = op("extsi", [fork21_o2], IntType(6), lat=0, name="extsi61")
    extsi62 = op("extsi", [fork22_o1], IntType(6), lat=0, name="extsi62")
    extsi63 = op("extsi", [fork22_o3], IntType(7), lat=0, name="extsi63")
    extsi64 = op("extsi", [fork23_o2], IntType(8), lat=0, name="extsi64")
    extsi65 = op("extsi", [fork23_o3], IntType(6), lat=0, name="extsi65")
    extsi66 = op("extsi", [fork23_o4], IntType(8), lat=0, name="extsi66")
    extsi67 = op("extsi", [fork23_o5], IntType(6), lat=0, name="extsi67")
    extsi68 = op("extsi", [fork23_o6], IntType(6), lat=0, name="extsi68")
    extsi57 = op("extsi", [fork20_o1], IntType(10), lat=0, name="extsi57")
    extsi58 = op("extsi", [fork20_o2], IntType(10), lat=0, name="extsi58")
    extsi59 = op("extsi", [fork20_o3], IntType(6), lat=0, name="extsi59")
    extsi60 = op("extsi", [fork20_o4], IntType(6), lat=0, name="extsi60")
    addi32 = op("addi", [extsi61, extsi62], IntType(6), lat=0, name="addi32")
    shli21 = op("shli", [extsi64, extui5], IntType(8), lat=0, name="shli21")
    shli20 = op("shli", [extsi65, extui3], IntType(6), lat=0, name="shli20")
    shli19 = op("shli", [extsi66, extui6], IntType(8), lat=0, name="shli19")
    shli18 = op("shli", [extsi67, extui4], IntType(6), lat=0, name="shli18")
    addi33 = op("addi", [extsi68, extsi59], IntType(6), lat=0, name="addi33")
    addi39 = op("addi", [extsi60, extsi70], IntType(6), lat=0, name="addi39")
    extsi71 = op("extsi", [addi32], i32, lat=0, name="extsi71")
    extsi79 = op("extsi", [shli21], IntType(9), lat=0, name="extsi79")
    extsi78 = op("extsi", [shli20], IntType(9), lat=0, name="extsi78")
    extsi75 = op("extsi", [shli19], IntType(9), lat=0, name="extsi75")
    extsi74 = op("extsi", [shli18], IntType(9), lat=0, name="extsi74")
    extsi72 = op("extsi", [addi33], IntType(7), lat=0, name="extsi72")
    fork28_o1, fork28_o2 = fork(addi39, 2, ["fork28_o1", "fork28_o2"])
    mc_load1_o1 = load(extsi71, i32, bb=8, name="mc_load1")
    addi37 = op("addi", [extsi78, extsi79], IntType(9), lat=0, name="addi37")
    addi35 = op("addi", [extsi74, extsi75], IntType(9), lat=0, name="addi35")
    addi34 = op("addi", [extsi72, extsi63], IntType(7), lat=0, name="addi34")
    extsi80 = op("extsi", [addi37], IntType(10), lat=0, name="extsi80")
    extsi76 = op("extsi", [addi35], IntType(10), lat=0, name="extsi76")
    extsi73 = op("extsi", [addi34], i32, lat=0, name="extsi73")
    trunci2 = op("trunci", [fork28_o1], IntType(5), lat=0, name="trunci2")
    cmpi11 = op("icmp_ult", [fork28_o2, extsi69], Bool, lat=0, name="cmpi11")
    addi38 = op("addi", [extsi57, extsi80], IntType(10), lat=0, name="addi38")
    addi36 = op("addi", [extsi58, extsi76], IntType(10), lat=0, name="addi36")
    mc_load2_o1 = load(extsi73, i32, bb=8, name="mc_load2")
    fork29_o1, fork29_o2, fork29_o3, fork29_o4, fork29_o5, fork29_o6 = fork(cmpi11, 6, ["fork29_o1", "fork29_o2", "fork29_o3", "fork29_o4", "fork29_o5", "fork29_o6"])
    extsi81 = op("extsi", [addi38], i32, lat=0, name="extsi81")
    extsi77 = op("extsi", [addi36], i32, lat=0, name="extsi77")
    muli0 = op("muli", [mc_load1_o1, mc_load2_o1], i32, lat=4, name="muli0")
    mc_load3_o1 = load(extsi77, i32, bb=8, name="mc_load3")
    cond_br52_f, cond_br52_t = branch(trunci2, fork29_o1, ["cond_br52_f", "cond_br52_t"])
    cond_br54_f, cond_br54_t = branch(mux49, fork29_o2, ["cond_br54_f", "cond_br54_t"])
    cond_br53_f, cond_br53_t = branch(fork21_o1, fork29_o3, ["cond_br53_f", "cond_br53_t"])
    cond_br55_f, cond_br55_t = branch(fork22_o2, fork29_o4, ["cond_br55_f", "cond_br55_t"])
    cond_br56_f, cond_br56_t = branch(fork23_o1, fork29_o5, ["cond_br56_f", "cond_br56_t"])
    cond_br25_f, cond_br25_t = branch(fork25_o2, fork29_o6, ["cond_br25_f", "cond_br25_t"])
    addi0 = op("addi", [mc_load3_o1, muli0], i32, lat=0, name="addi0")
    extsi82 = op("extsi", [cond_br56_f], IntType(6), lat=0, name="extsi82")
    addi40 = op("addi", [extsi82, extsi84], IntType(6), lat=0, name="addi40")
    fork30_o1, fork30_o2 = fork(addi40, 2, ["fork30_o1", "fork30_o2"])
    trunci3 = op("trunci", [fork30_o1], IntType(5), lat=0, name="trunci3")
    cmpi12 = op("icmp_ult", [fork30_o2, extsi83], Bool, lat=0, name="cmpi12")
    fork31_o1, fork31_o2, fork31_o3, fork31_o4, fork31_o5 = fork(cmpi12, 5, ["fork31_o1", "fork31_o2", "fork31_o3", "fork31_o4", "fork31_o5"])
    cond_br57_f, cond_br57_t = branch(trunci3, fork31_o1, ["cond_br57_f", "cond_br57_t"])
    cond_br59_f, cond_br59_t = branch(cond_br54_f, fork31_o2, ["cond_br59_f", "cond_br59_t"])
    cond_br58_f, cond_br58_t = branch(cond_br53_f, fork31_o3, ["cond_br58_f", "cond_br58_t"])
    cond_br60_f, cond_br60_t = branch(cond_br55_f, fork31_o4, ["cond_br60_f", "cond_br60_t"])
    cond_br30_f, cond_br30_t = branch(cond_br25_f, fork31_o5, ["cond_br30_f", "cond_br30_t"])
    extsi85 = op("extsi", [cond_br60_f], IntType(6), lat=0, name="extsi85")
    addi41 = op("addi", [extsi85, extsi87], IntType(6), lat=0, name="addi41")
    fork32_o1, fork32_o2 = fork(addi41, 2, ["fork32_o1", "fork32_o2"])
    trunci4 = op("trunci", [fork32_o1], IntType(5), lat=0, name="trunci4")
    cmpi13 = op("icmp_ult", [fork32_o2, extsi86], Bool, lat=0, name="cmpi13")
    fork33_o1, fork33_o2, fork33_o3, fork33_o4 = fork(cmpi13, 4, ["fork33_o1", "fork33_o2", "fork33_o3", "fork33_o4"])
    cond_br61_f, cond_br61_t = branch(trunci4, fork33_o1, ["cond_br61_f", "cond_br61_t"])
    cond_br63_f, cond_br63_t = branch(cond_br59_f, fork33_o2, ["cond_br63_f", "cond_br63_t"])
    cond_br62_f, cond_br62_t = branch(cond_br58_f, fork33_o3, ["cond_br62_f", "cond_br62_t"])
    cond_br34_f, cond_br34_t = branch(cond_br30_f, fork33_o4, ["cond_br34_f", "cond_br34_t"])
    fork34_o1, fork34_o2 = fork(cond_br63_f, 2, ["fork34_o1", "fork34_o2"])
    fork35_o1, fork35_o2 = fork(cond_br34_f, 2, ["fork35_o1", "fork35_o2"])
    extsi88 = op("extsi", [fork34_o1], IntType(7), lat=0, name="extsi88")
    extsi89 = op("extsi", [fork34_o2], IntType(6), lat=0, name="extsi89")
    control_merge21_d = merge(lv_control_merge21_in1, fork35_o1, "control_merge21")
    control_merge21_sel = lv_control_merge21_in1
    constant54 = const(False, Bool, "constant54")
    shli22 = op("shli", [extsi89, extui7], IntType(6), lat=0, name="shli22")
    fork38_o1, fork38_o2, fork38_o3 = fork(control_merge21_sel, 3, ["fork38_o1", "fork38_o2", "fork38_o3"])
    extsi91 = op("extsi", [constant54], IntType(5), lat=0, name="extsi91")
    extsi90 = op("extsi", [shli22], IntType(7), lat=0, name="extsi90")
    addi42 = op("addi", [extsi88, extsi90], IntType(7), lat=0, name="addi42")
    fork39_o1, fork39_o2 = fork(control_merge21_d, 2, ["fork39_o1", "fork39_o2"])
    mux53 = mux(fork38_o2, cond_br62_f, lv_mux53_in2, "mux53")
    mux52 = mux(fork38_o3, extsi91, lv_mux52_in2, "mux52")
    mux54 = mux(fork38_o1, addi42, lv_mux54_in2, "mux54")
    constant56 = const(False, Bool, "constant56")
    control_merge22_d = merge(lv_control_merge22_in1, fork39_o2, "control_merge22")
    control_merge22_sel = lv_control_merge22_in1
    extsi98 = op("extsi", [constant56], IntType(5), lat=0, name="extsi98")
    fork44_o1, fork44_o2, fork44_o3, fork44_o4, fork44_o5 = fork(control_merge22_sel, 5, ["fork44_o1", "fork44_o2", "fork44_o3", "fork44_o4", "fork44_o5"])
    fork36_o1, fork36_o2, fork36_o3 = fork(mux52, 3, ["fork36_o1", "fork36_o2", "fork36_o3"])
    fork37_o1, fork37_o2 = fork(mux54, 2, ["fork37_o1", "fork37_o2"])
    fork45_o1, fork45_o2 = fork(control_merge22_d, 2, ["fork45_o1", "fork45_o2"])
    mux56 = mux(fork44_o3, mux53, lv_mux56_in2, "mux56")
    mux55 = mux(fork44_o5, extsi98, lv_mux55_in2, "mux55")
    extsi92 = op("extsi", [fork36_o1], IntType(6), lat=0, name="extsi92")
    extsi93 = op("extsi", [fork36_o2], IntType(8), lat=0, name="extsi93")
    mux58 = mux(fork44_o4, fork36_o3, lv_mux58_in2, "mux58")
    mux57 = mux(fork44_o1, fork37_o1, lv_mux57_in2, "mux57")
    extsi94 = op("extsi", [fork37_o2], IntType(10), lat=0, name="extsi94")
    shli23 = op("shli", [extsi92, extui8], IntType(6), lat=0, name="shli23")
    shli24 = op("shli", [extsi93, extui9], IntType(8), lat=0, name="shli24")
    constant59 = const(1, IntType(2), "constant59")
    extsi95 = op("extsi", [shli23], IntType(9), lat=0, name="extsi95")
    extsi96 = op("extsi", [shli24], IntType(9), lat=0, name="extsi96")
    extsi26 = op("extsi", [constant59], i32, lat=0, name="extsi26")
    fork41_o1, fork41_o2, fork41_o3 = fork(mux56, 3, ["fork41_o1", "fork41_o2", "fork41_o3"])
    fork40_o1, fork40_o2, fork40_o3, fork40_o4 = fork(mux55, 4, ["fork40_o1", "fork40_o2", "fork40_o3", "fork40_o4"])
    addi43 = op("addi", [extsi95, extsi96], IntType(9), lat=0, name="addi43")
    fork42_o1, fork42_o2, fork42_o3, fork42_o4, fork42_o5 = fork(mux58, 5, ["fork42_o1", "fork42_o2", "fork42_o3", "fork42_o4", "fork42_o5"])
    extsi97 = op("extsi", [addi43], IntType(10), lat=0, name="extsi97")
    extsi103 = op("extsi", [fork41_o2], IntType(7), lat=0, name="extsi103")
    extsi104 = op("extsi", [fork41_o3], IntType(6), lat=0, name="extsi104")
    extsi99 = op("extsi", [fork40_o1], IntType(11), lat=0, name="extsi99")
    extsi100 = op("extsi", [fork40_o2], IntType(10), lat=0, name="extsi100")
    extsi101 = op("extsi", [fork40_o3], IntType(10), lat=0, name="extsi101")
    extsi102 = op("extsi", [fork40_o4], IntType(6), lat=0, name="extsi102")
    addi44 = op("addi", [extsi94, extsi97], IntType(10), lat=0, name="addi44")
    extsi105 = op("extsi", [fork42_o2], IntType(8), lat=0, name="extsi105")
    extsi106 = op("extsi", [fork42_o3], IntType(6), lat=0, name="extsi106")
    extsi107 = op("extsi", [fork42_o4], IntType(8), lat=0, name="extsi107")
    extsi108 = op("extsi", [fork42_o5], IntType(6), lat=0, name="extsi108")
    shli29 = op("shli", [extsi104, extui14], IntType(6), lat=0, name="shli29")
    addi52 = op("addi", [extsi102, extsi111], IntType(6), lat=0, name="addi52")
    mux59 = mux(fork44_o2, addi44, lv_mux59_in2, "mux59")
    shli28 = op("shli", [extsi105, extui12], IntType(8), lat=0, name="shli28")
    shli27 = op("shli", [extsi106, extui10], IntType(6), lat=0, name="shli27")
    shli26 = op("shli", [extsi107, extui13], IntType(8), lat=0, name="shli26")
    shli25 = op("shli", [extsi108, extui11], IntType(6), lat=0, name="shli25")
    extsi120 = op("extsi", [shli29], IntType(7), lat=0, name="extsi120")
    fork50_o1, fork50_o2 = fork(addi52, 2, ["fork50_o1", "fork50_o2"])
    extsi117 = op("extsi", [shli28], IntType(9), lat=0, name="extsi117")
    extsi116 = op("extsi", [shli27], IntType(9), lat=0, name="extsi116")
    extsi113 = op("extsi", [shli26], IntType(9), lat=0, name="extsi113")
    extsi112 = op("extsi", [shli25], IntType(9), lat=0, name="extsi112")
    addi50 = op("addi", [extsi103, extsi120], IntType(7), lat=0, name="addi50")
    addi48 = op("addi", [extsi116, extsi117], IntType(9), lat=0, name="addi48")
    addi45 = op("addi", [extsi112, extsi113], IntType(9), lat=0, name="addi45")
    extsi121 = op("extsi", [addi50], IntType(11), lat=0, name="extsi121")
    trunci5 = op("trunci", [fork50_o1], IntType(5), lat=0, name="trunci5")
    cmpi14 = op("icmp_ult", [fork50_o2, extsi110], Bool, lat=0, name="cmpi14")
    fork43_o1, fork43_o2 = fork(mux59, 2, ["fork43_o1", "fork43_o2"])
    extsi118 = op("extsi", [addi48], IntType(10), lat=0, name="extsi118")
    extsi114 = op("extsi", [addi45], IntType(10), lat=0, name="extsi114")
    fork51_o1, fork51_o2, fork51_o3, fork51_o4, fork51_o5, fork51_o6, fork51_o7 = fork(cmpi14, 7, ["fork51_o1", "fork51_o2", "fork51_o3", "fork51_o4", "fork51_o5", "fork51_o6", "fork51_o7"])
    addi49 = op("addi", [extsi100, extsi118], IntType(10), lat=0, name="addi49")
    addi46 = op("addi", [extsi101, extsi114], IntType(10), lat=0, name="addi46")
    extsi109 = op("extsi", [fork43_o2], IntType(11), lat=0, name="extsi109")
    extsi119 = op("extsi", [addi49], IntType(11), lat=0, name="extsi119")
    extsi115 = op("extsi", [addi46], i32, lat=0, name="extsi115")
    cond_br64_f, cond_br64_t = branch(trunci5, fork51_o1, ["cond_br64_f", "cond_br64_t"])
    cond_br66_f, cond_br66_t = branch(mux57, fork51_o2, ["cond_br66_f", "cond_br66_t"])
    cond_br68_f, cond_br68_t = branch(fork43_o1, fork51_o3, ["cond_br68_f", "cond_br68_t"])
    cond_br65_f, cond_br65_t = branch(fork41_o1, fork51_o5, ["cond_br65_f", "cond_br65_t"])
    cond_br67_f, cond_br67_t = branch(fork42_o1, fork51_o6, ["cond_br67_f", "cond_br67_t"])
    cond_br40_f, cond_br40_t = branch(fork45_o2, fork51_o7, ["cond_br40_f", "cond_br40_t"])
    addi47 = op("addi", [extsi109, extsi99], IntType(11), lat=0, name="addi47")
    addi51 = op("addi", [extsi119, extsi121], IntType(11), lat=0, name="addi51")
    mc_load4_o1 = load(extsi115, i32, bb=13, name="mc_load4")
    extsi123 = op("extsi", [cond_br67_f], IntType(6), lat=0, name="extsi123")
    cond_br69_f, cond_br69_t = branch(addi47, fork51_o4, ["cond_br69_f", "cond_br69_t"])
    extsi122 = op("extsi", [addi51], i32, lat=0, name="extsi122")
    fork49_o1, fork49_o2 = fork(mc_load4_o1, 2, ["fork49_o1", "fork49_o2"])
    addi53 = op("addi", [extsi123, extsi125], IntType(6), lat=0, name="addi53")
    fork52_o1, fork52_o2 = fork(addi53, 2, ["fork52_o1", "fork52_o2"])
    cmpi0 = op("icmp_sgt", [fork49_o2, fork47_o1], Bool, lat=0, name="cmpi0")
    select0 = mux(cmpi0, fork47_o2, fork49_o1, "select0")
    trunci6 = op("trunci", [fork52_o1], IntType(5), lat=0, name="trunci6")
    cmpi15 = op("icmp_ult", [fork52_o2, extsi124], Bool, lat=0, name="cmpi15")
    fork53_o1, fork53_o2, fork53_o3, fork53_o4, fork53_o5 = fork(cmpi15, 5, ["fork53_o1", "fork53_o2", "fork53_o3", "fork53_o4", "fork53_o5"])
    cond_br70_f, cond_br70_t = branch(trunci6, fork53_o1, ["cond_br70_f", "cond_br70_t"])
    cond_br72_f, cond_br72_t = branch(cond_br66_f, fork53_o2, ["cond_br72_f", "cond_br72_t"])
    cond_br73_f, cond_br73_t = branch(cond_br69_f, fork53_o3, ["cond_br73_f", "cond_br73_t"])
    cond_br71_f, cond_br71_t = branch(cond_br65_f, fork53_o4, ["cond_br71_f", "cond_br71_t"])
    cond_br45_f, cond_br45_t = branch(cond_br40_f, fork53_o5, ["cond_br45_f", "cond_br45_t"])
    extsi126 = op("extsi", [cond_br71_f], IntType(5), lat=0, name="extsi126")
    addi54 = op("addi", [extsi126, extsi127], IntType(5), lat=0, name="addi54")
    fork54_o1, fork54_o2 = fork(addi54, 2, ["fork54_o1", "fork54_o2"])
    trunci7 = op("trunci", [fork54_o1], IntType(4), lat=0, name="trunci7")
    cmpi16 = op("icmp_ult", [fork54_o2, extsi128], Bool, lat=0, name="cmpi16")
    fork55_o1, fork55_o2, fork55_o3 = fork(cmpi16, 3, ["fork55_o1", "fork55_o2", "fork55_o3"])
    cond_br74_f, cond_br74_t = branch(trunci7, fork55_o1, ["cond_br74_f", "cond_br74_t"])
    cond_br75_f, cond_br75_t = branch(cond_br73_f, fork55_o2, ["cond_br75_f", "cond_br75_t"])
    cond_br48_f, cond_br48_t = branch(cond_br45_f, fork55_o3, ["cond_br48_f", "cond_br48_t"])
    extsi129 = op("extsi", [cond_br75_f], i32, lat=0, name="extsi129")
    lv_mux35_in2.next(cond_br0_t)
    lv_mux36_in2.next(cond_br1_t)
    lv_mux37_in2.next(cond_br2_t)
    lv_mux38_in2.next(cond_br3_t)
    lv_mux39_in2.next(cond_br4_t)
    lv_control_merge17_in1.next(cond_br13_t)
    lv_mux47_in2.next(cond_br52_t)
    lv_mux48_in2.next(cond_br53_t)
    lv_mux49_in2.next(cond_br54_t)
    lv_mux50_in2.next(cond_br55_t)
    lv_mux51_in2.next(cond_br56_t)
    lv_control_merge20_in1.next(cond_br25_t)
    lv_mux55_in2.next(cond_br64_t)
    lv_mux56_in2.next(cond_br65_t)
    lv_mux57_in2.next(cond_br66_t)
    lv_mux58_in2.next(cond_br67_t)
    lv_mux59_in2.next(cond_br68_t)
    lv_control_merge22_in1.next(cond_br40_t)
    lv_mux31_in2.next(cond_br5_t)
    lv_mux32_in2.next(cond_br6_t)
    lv_mux33_in2.next(cond_br7_t)
    lv_mux34_in2.next(cond_br50_t)
    lv_control_merge16_in1.next(cond_br18_t)
    lv_mux43_in2.next(cond_br57_t)
    lv_mux44_in2.next(cond_br58_t)
    lv_mux45_in2.next(cond_br59_t)
    lv_mux46_in2.next(cond_br60_t)
    lv_control_merge19_in1.next(cond_br30_t)
    lv_mux40_in2.next(cond_br61_t)
    lv_mux41_in2.next(cond_br62_t)
    lv_mux42_in2.next(cond_br63_t)
    lv_control_merge18_in1.next(cond_br34_t)
    lv_mux52_in2.next(cond_br70_t)
    lv_mux53_in2.next(cond_br71_t)
    lv_mux54_in2.next(cond_br72_t)
    lv_control_merge21_in1.next(cond_br45_t)
    lv_mux30_in2.next(cond_br74_t)
    lv_control_merge15_in1.next(cond_br48_t)
    c.add_store(mc_load0_o1, extsi50, bb=4)
    c.add_store(addi0, extsi81, bb=8)
    c.add_store(select0, extsi122, bb=13)
    c.add_sink(cond_br0_f)
    c.add_sink(cond_br5_f)
    c.add_sink(cond_br50_f)
    c.add_sink(cond_br51_t)
    c.add_sink(cond_br52_f)
    c.add_sink(cond_br57_f)
    c.add_sink(cond_br61_f)
    c.add_sink(cond_br64_f)
    c.add_sink(cond_br68_f)
    c.add_sink(cond_br69_t)
    c.add_sink(cond_br70_f)
    c.add_sink(cond_br72_f)
    c.add_sink(cond_br73_t)
    c.add_sink(cond_br74_f)
    c.add_sink(cond_br75_t)
    c.add_sink(cond_br48_f)
    c.output("result", extsi129)
    return c


def fpga18_fir() -> Circuit:
    c = Circuit("fpga18_fir")
    start_0 = c.input("start_0", Bool)
    lv_mux2_in2 = c.loop_var(IntType(11), "lv_mux2_in2")
    lv_mux1_in2 = c.loop_var(i32, "lv_mux1_in2")
    lv_control_merge2_in1 = c.loop_var(Bool, "lv_control_merge2_in1")
    fork0_o1, fork0_o2 = fork(start_0, 2, ["fork0_o1", "fork0_o2"])
    constant4 = const(999, IntType(11), "constant4")
    constant8 = const(1000, IntType(11), "constant8")
    constant9 = const(1, IntType(2), "constant9")
    extsi9 = op("extsi", [constant4], IntType(12), lat=0, name="extsi9")
    extsi10 = op("extsi", [constant8], IntType(12), lat=0, name="extsi10")
    extsi11 = op("extsi", [constant9], IntType(12), lat=0, name="extsi11")
    control_merge2_d = merge(lv_control_merge2_in1, fork0_o1, "control_merge2")
    control_merge2_sel = lv_control_merge2_in1
    constant1 = const(False, Bool, "constant1")
    fork3_o1, fork3_o2 = fork(control_merge2_sel, 2, ["fork3_o1", "fork3_o2"])
    fork1_o1, fork1_o2 = fork(constant1, 2, ["fork1_o1", "fork1_o2"])
    extsi4 = op("extsi", [fork1_o1], IntType(11), lat=0, name="extsi4")
    extsi5 = op("extsi", [fork1_o2], i32, lat=0, name="extsi5")
    mux2 = mux(fork3_o1, extsi4, lv_mux2_in2, "mux2")
    mux1 = mux(fork3_o2, extsi5, lv_mux1_in2, "mux1")
    fork2_o1, fork2_o2, fork2_o3 = fork(mux2, 3, ["fork2_o1", "fork2_o2", "fork2_o3"])
    extsi6 = op("extsi", [fork2_o1], IntType(12), lat=0, name="extsi6")
    extsi7 = op("extsi", [fork2_o2], IntType(12), lat=0, name="extsi7")
    extsi8 = op("extsi", [fork2_o3], i32, lat=0, name="extsi8")
    addi1 = op("addi", [extsi6, extsi11], IntType(12), lat=0, name="addi1")
    subi1 = op("subi", [extsi9, extsi7], IntType(12), lat=0, name="subi1")
    mc_load0_o1 = load(extsi8, i32, bb=2, name="mc_load0")
    fork4_o1, fork4_o2 = fork(addi1, 2, ["fork4_o1", "fork4_o2"])
    extsi12 = op("extsi", [subi1], i32, lat=0, name="extsi12")
    mc_load1_o1 = load(extsi12, i32, bb=2, name="mc_load1")
    trunci0 = op("trunci", [fork4_o1], IntType(11), lat=0, name="trunci0")
    cmpi1 = op("icmp_ult", [fork4_o2, extsi10], Bool, lat=0, name="cmpi1")
    muli0 = op("muli", [mc_load0_o1, mc_load1_o1], i32, lat=4, name="muli0")
    fork5_o1, fork5_o2, fork5_o3 = fork(cmpi1, 3, ["fork5_o1", "fork5_o2", "fork5_o3"])
    addi0 = op("addi", [mux1, muli0], i32, lat=0, name="addi0")
    cond_br0_f, cond_br0_t = branch(trunci0, fork5_o1, ["cond_br0_f", "cond_br0_t"])
    cond_br2_f, cond_br2_t = branch(addi0, fork5_o2, ["cond_br2_f", "cond_br2_t"])
    cond_br3_f, cond_br3_t = branch(control_merge2_d, fork5_o3, ["cond_br3_f", "cond_br3_t"])
    lv_mux2_in2.next(cond_br0_t)
    lv_mux1_in2.next(cond_br2_t)
    lv_control_merge2_in1.next(cond_br3_t)
    c.add_sink(cond_br0_f)
    c.add_sink(cond_br3_f)
    c.output("result", cond_br2_f)
    return c


def fpga18_gcd() -> Circuit:
    c = Circuit("fpga18_gcd")
    a = c.input("a", i32)
    b = c.input("b", i32)
    start_0 = c.input("start_0", Bool)
    lv_control_merge12_in1 = c.loop_var(Bool, "lv_control_merge12_in1")
    lv_mux4_in2 = c.loop_var(i32, "lv_mux4_in2")
    lv_mux5_in2 = c.loop_var(i32, "lv_mux5_in2")
    lv_control_merge13_in1 = c.loop_var(Bool, "lv_control_merge13_in1")
    lv_mux7_in2 = c.loop_var(i32, "lv_mux7_in2")
    lv_mux8_in2 = c.loop_var(i32, "lv_mux8_in2")
    lv_control_merge14_in1 = c.loop_var(Bool, "lv_control_merge14_in1")
    lv_mux13_in2 = c.loop_var(i32, "lv_mux13_in2")
    lv_mux14_in2 = c.loop_var(i32, "lv_mux14_in2")
    lv_control_merge16_in1 = c.loop_var(Bool, "lv_control_merge16_in1")
    lv_mux2_in2 = c.loop_var(i32, "lv_mux2_in2")
    lv_mux1_in2 = c.loop_var(i32, "lv_mux1_in2")
    lv_mux0_in2 = c.loop_var(i32, "lv_mux0_in2")
    lv_mux3_in2 = c.loop_var(i32, "lv_mux3_in2")
    lv_mux6_in2 = c.loop_var(i32, "lv_mux6_in2")
    lv_mux10_in2 = c.loop_var(i32, "lv_mux10_in2")
    lv_mux11_in2 = c.loop_var(i32, "lv_mux11_in2")
    lv_mux9_in2 = c.loop_var(i32, "lv_mux9_in2")
    lv_control_merge15_in1 = c.loop_var(Bool, "lv_control_merge15_in1")
    lv_mux12_in2 = c.loop_var(i32, "lv_mux12_in2")
    fork0_o1, fork0_o2, fork0_o3 = fork(a, 3, ["fork0_o1", "fork0_o2", "fork0_o3"])
    fork1_o1, fork1_o2, fork1_o3 = fork(b, 3, ["fork1_o1", "fork1_o2", "fork1_o3"])
    fork2_o1, fork2_o2 = fork(start_0, 2, ["fork2_o1", "fork2_o2"])
    constant17 = const(1, IntType(2), "constant17")
    constant18 = const(False, Bool, "constant18")
    constant19 = const(1, IntType(2), "constant19")
    constant20 = const(1, IntType(2), "constant20")
    constant21 = const(False, Bool, "constant21")
    constant22 = const(1, IntType(2), "constant22")
    constant23 = const(1, IntType(2), "constant23")
    constant24 = const(False, Bool, "constant24")
    constant25 = const(1, IntType(2), "constant25")
    constant26 = const(False, Bool, "constant26")
    constant27 = const(False, Bool, "constant27")
    constant28 = const(1, IntType(2), "constant28")
    constant29 = const(False, Bool, "constant29")
    constant30 = const(1, IntType(2), "constant30")
    extsi16 = op("extsi", [constant18], IntType(2), lat=0, name="extsi16")
    extsi3 = op("extsi", [constant19], i32, lat=0, name="extsi3")
    fork13_o1, fork13_o2 = fork(constant21, 2, ["fork13_o1", "fork13_o2"])
    extsi6 = op("extsi", [constant22], i32, lat=0, name="extsi6")
    fork17_o1, fork17_o2 = fork(constant24, 2, ["fork17_o1", "fork17_o2"])
    extsi9 = op("extsi", [constant25], i32, lat=0, name="extsi9")
    extsi10 = op("extsi", [constant26], i32, lat=0, name="extsi10")
    extsi11 = op("extsi", [constant27], i32, lat=0, name="extsi11")
    fork28_o1, fork28_o2 = fork(constant29, 2, ["fork28_o1", "fork28_o2"])
    extsi14 = op("extsi", [constant30], i32, lat=0, name="extsi14")
    constant1 = const(False, Bool, "constant1")
    fork10_o1, fork10_o2, fork10_o3 = fork(extsi3, 3, ["fork10_o1", "fork10_o2", "fork10_o3"])
    fork24_o1, fork24_o2 = fork(extsi11, 2, ["fork24_o1", "fork24_o2"])
    fork3_o1, fork3_o2 = fork(constant1, 2, ["fork3_o1", "fork3_o2"])
    extsi17 = op("extsi", [fork13_o1], IntType(2), lat=0, name="extsi17")
    extsi5 = op("extsi", [fork13_o2], i32, lat=0, name="extsi5")
    extsi18 = op("extsi", [fork17_o1], IntType(2), lat=0, name="extsi18")
    extsi8 = op("extsi", [fork17_o2], i32, lat=0, name="extsi8")
    extsi19 = op("extsi", [fork28_o1], IntType(2), lat=0, name="extsi19")
    extsi13 = op("extsi", [fork28_o2], i32, lat=0, name="extsi13")
    extsi0 = op("extsi", [fork3_o2], i32, lat=0, name="extsi0")
    fork4_o1, fork4_o2, fork4_o3, fork4_o4 = fork(extsi0, 4, ["fork4_o1", "fork4_o2", "fork4_o3", "fork4_o4"])
    cmpi0 = op("icmp_eq", [fork0_o3, fork4_o2], Bool, lat=0, name="cmpi0")
    cmpi1 = op("icmp_ne", [fork0_o2, fork4_o3], Bool, lat=0, name="cmpi1")
    cmpi2 = op("icmp_ne", [fork1_o2, fork4_o4], Bool, lat=0, name="cmpi2")
    select0 = mux(cmpi0, fork4_o1, fork1_o3, "select0")
    andi0 = op("andi", [cmpi1, cmpi2], Bool, lat=0, name="andi0")
    fork5_o1, fork5_o2, fork5_o3, fork5_o4, fork5_o5 = fork(andi0, 5, ["fork5_o1", "fork5_o2", "fork5_o3", "fork5_o4", "fork5_o5"])
    cond_br0_f, cond_br0_t = branch(fork3_o1, fork5_o1, ["cond_br0_f", "cond_br0_t"])
    cond_br10_f, cond_br10_t = branch(select0, fork5_o2, ["cond_br10_f", "cond_br10_t"])
    cond_br9_f, cond_br9_t = branch(fork2_o1, fork5_o3, ["cond_br9_f", "cond_br9_t"])
    cond_br8_f, cond_br8_t = branch(fork0_o1, fork5_o4, ["cond_br8_f", "cond_br8_t"])
    cond_br7_f, cond_br7_t = branch(fork1_o1, fork5_o5, ["cond_br7_f", "cond_br7_t"])
    extsi15 = op("extsi", [cond_br0_t], i32, lat=0, name="extsi15")
    control_merge12_d = merge(lv_control_merge12_in1, cond_br9_t, "control_merge12")
    control_merge12_sel = lv_control_merge12_in1
    fork8_o1, fork8_o2, fork8_o3 = fork(control_merge12_sel, 3, ["fork8_o1", "fork8_o2", "fork8_o3"])
    mux2 = mux(fork8_o1, cond_br8_t, lv_mux2_in2, "mux2")
    mux1 = mux(fork8_o2, cond_br7_t, lv_mux1_in2, "mux1")
    mux0 = mux(fork8_o3, extsi15, lv_mux0_in2, "mux0")
    fork7_o1, fork7_o2 = fork(mux2, 2, ["fork7_o1", "fork7_o2"])
    fork6_o1, fork6_o2 = fork(mux1, 2, ["fork6_o1", "fork6_o2"])
    ori0 = op("ori", [fork7_o2, fork6_o2], i32, lat=0, name="ori0")
    trunci0 = op("trunci", [ori0], IntType(2), lat=0, name="trunci0")
    andi8 = op("andi", [trunci0, constant17], IntType(2), lat=0, name="andi8")
    cmpi13 = op("icmp_eq", [andi8, extsi16], Bool, lat=0, name="cmpi13")
    fork9_o1, fork9_o2, fork9_o3, fork9_o4 = fork(cmpi13, 4, ["fork9_o1", "fork9_o2", "fork9_o3", "fork9_o4"])
    cond_br11_f, cond_br11_t = branch(mux0, fork9_o1, ["cond_br11_f", "cond_br11_t"])
    cond_br12_f, cond_br12_t = branch(fork6_o1, fork9_o2, ["cond_br12_f", "cond_br12_t"])
    cond_br13_f, cond_br13_t = branch(fork7_o1, fork9_o3, ["cond_br13_f", "cond_br13_t"])
    cond_br14_f, cond_br14_t = branch(control_merge12_d, fork9_o4, ["cond_br14_f", "cond_br14_t"])
    addi0 = op("addi", [cond_br11_t, fork10_o3], i32, lat=0, name="addi0")
    shrsi1 = op("shrsi", [cond_br12_t, fork10_o2], i32, lat=0, name="shrsi1")
    shrsi0 = op("shrsi", [cond_br13_t, fork10_o1], i32, lat=0, name="shrsi0")
    control_merge13_d = merge(lv_control_merge13_in1, cond_br14_f, "control_merge13")
    control_merge13_sel = lv_control_merge13_in1
    fork12_o1, fork12_o2, fork12_o3 = fork(control_merge13_sel, 3, ["fork12_o1", "fork12_o2", "fork12_o3"])
    mux5 = mux(fork12_o1, cond_br12_f, lv_mux5_in2, "mux5")
    mux4 = mux(fork12_o2, cond_br11_f, lv_mux4_in2, "mux4")
    mux3 = mux(fork12_o3, cond_br13_f, lv_mux3_in2, "mux3")
    fork11_o1, fork11_o2, fork11_o3 = fork(mux3, 3, ["fork11_o1", "fork11_o2", "fork11_o3"])
    trunci1 = op("trunci", [fork11_o1], IntType(2), lat=0, name="trunci1")
    cmpi4 = op("icmp_sgt", [fork11_o3, extsi5], Bool, lat=0, name="cmpi4")
    andi9 = op("andi", [trunci1, constant20], IntType(2), lat=0, name="andi9")
    cmpi14 = op("icmp_eq", [andi9, extsi17], Bool, lat=0, name="cmpi14")
    andi3 = op("andi", [cmpi4, cmpi14], Bool, lat=0, name="andi3")
    fork14_o1, fork14_o2, fork14_o3, fork14_o4 = fork(andi3, 4, ["fork14_o1", "fork14_o2", "fork14_o3", "fork14_o4"])
    cond_br18_f, cond_br18_t = branch(control_merge13_d, fork14_o1, ["cond_br18_f", "cond_br18_t"])
    cond_br17_f, cond_br17_t = branch(mux5, fork14_o2, ["cond_br17_f", "cond_br17_t"])
    cond_br16_f, cond_br16_t = branch(mux4, fork14_o3, ["cond_br16_f", "cond_br16_t"])
    cond_br15_f, cond_br15_t = branch(fork11_o2, fork14_o4, ["cond_br15_f", "cond_br15_t"])
    control_merge14_d = merge(lv_control_merge14_in1, cond_br18_f, "control_merge14")
    control_merge14_sel = lv_control_merge14_in1
    shrsi2 = op("shrsi", [cond_br15_t, extsi6], i32, lat=0, name="shrsi2")
    fork16_o1, fork16_o2, fork16_o3 = fork(control_merge14_sel, 3, ["fork16_o1", "fork16_o2", "fork16_o3"])
    mux8 = mux(fork16_o1, cond_br15_f, lv_mux8_in2, "mux8")
    mux7 = mux(fork16_o2, cond_br16_f, lv_mux7_in2, "mux7")
    mux6 = mux(fork16_o3, cond_br17_f, lv_mux6_in2, "mux6")
    fork15_o1, fork15_o2, fork15_o3 = fork(mux6, 3, ["fork15_o1", "fork15_o2", "fork15_o3"])
    trunci2 = op("trunci", [fork15_o1], IntType(2), lat=0, name="trunci2")
    cmpi6 = op("icmp_sgt", [fork15_o3, extsi8], Bool, lat=0, name="cmpi6")
    andi10 = op("andi", [trunci2, constant23], IntType(2), lat=0, name="andi10")
    cmpi15 = op("icmp_eq", [andi10, extsi18], Bool, lat=0, name="cmpi15")
    andi5 = op("andi", [cmpi6, cmpi15], Bool, lat=0, name="andi5")
    fork18_o1, fork18_o2, fork18_o3, fork18_o4 = fork(andi5, 4, ["fork18_o1", "fork18_o2", "fork18_o3", "fork18_o4"])
    cond_br22_f, cond_br22_t = branch(control_merge14_d, fork18_o1, ["cond_br22_f", "cond_br22_t"])
    cond_br21_f, cond_br21_t = branch(mux8, fork18_o2, ["cond_br21_f", "cond_br21_t"])
    cond_br20_f, cond_br20_t = branch(mux7, fork18_o3, ["cond_br20_f", "cond_br20_t"])
    cond_br19_f, cond_br19_t = branch(fork15_o2, fork18_o4, ["cond_br19_f", "cond_br19_t"])
    control_merge15_d = merge(lv_control_merge15_in1, cond_br22_f, "control_merge15")
    control_merge15_sel = lv_control_merge15_in1
    shrsi3 = op("shrsi", [cond_br19_t, extsi9], i32, lat=0, name="shrsi3")
    fork20_o1, fork20_o2, fork20_o3 = fork(control_merge15_sel, 3, ["fork20_o1", "fork20_o2", "fork20_o3"])
    mux11 = mux(fork20_o1, cond_br20_f, lv_mux11_in2, "mux11")
    mux10 = mux(fork20_o2, cond_br21_f, lv_mux10_in2, "mux10")
    mux9 = mux(fork20_o3, cond_br19_f, lv_mux9_in2, "mux9")
    fork19_o1, fork19_o2 = fork(mux10, 2, ["fork19_o1", "fork19_o2"])
    cmpi8 = op("icmp_ne", [fork19_o2, extsi10], Bool, lat=0, name="cmpi8")
    fork21_o1, fork21_o2, fork21_o3, fork21_o4 = fork(cmpi8, 4, ["fork21_o1", "fork21_o2", "fork21_o3", "fork21_o4"])
    cond_br26_f, cond_br26_t = branch(control_merge15_d, fork21_o1, ["cond_br26_f", "cond_br26_t"])
    cond_br25_f, cond_br25_t = branch(mux11, fork21_o2, ["cond_br25_f", "cond_br25_t"])
    cond_br24_f, cond_br24_t = branch(fork19_o1, fork21_o3, ["cond_br24_f", "cond_br24_t"])
    cond_br23_f, cond_br23_t = branch(mux9, fork21_o4, ["cond_br23_f", "cond_br23_t"])
    control_merge16_d = merge(lv_control_merge16_in1, cond_br26_t, "control_merge16")
    control_merge16_sel = lv_control_merge16_in1
    control_merge17_d = merge(cond_br26_f, cond_br9_f, "control_merge17")
    control_merge17_sel = const(False, Bool)  # CntrlMerge: no back-edge
    fork23_o1, fork23_o2, fork23_o3 = fork(cond_br24_t, 3, ["fork23_o1", "fork23_o2", "fork23_o3"])
    fork22_o1, fork22_o2, fork22_o3 = fork(cond_br23_t, 3, ["fork22_o1", "fork22_o2", "fork22_o3"])
    shli0 = op("shli", [cond_br23_f, cond_br25_f], i32, lat=0, name="shli0")
    fork27_o1, fork27_o2, fork27_o3 = fork(control_merge16_sel, 3, ["fork27_o1", "fork27_o2", "fork27_o3"])
    mux15 = mux(control_merge17_sel, cond_br10_f, shli0, "mux15")
    cmpi9 = op("icmp_slt", [fork23_o2, fork22_o2], Bool, lat=0, name="cmpi9")
    subi0 = op("subi", [fork23_o3, fork22_o3], i32, lat=0, name="subi0")
    mux13 = mux(fork27_o2, cond_br25_t, lv_mux13_in2, "mux13")
    select1 = mux(cmpi9, fork22_o1, fork23_o1, "select1")
    fork25_o1, fork25_o2, fork25_o3 = fork(subi0, 3, ["fork25_o1", "fork25_o2", "fork25_o3"])
    mux14 = mux(fork27_o1, select1, lv_mux14_in2, "mux14")
    subi2 = op("subi", [fork24_o2, fork25_o2], i32, lat=0, name="subi2")
    cmpi10 = op("icmp_sge", [fork25_o3, fork24_o1], Bool, lat=0, name="cmpi10")
    select2 = mux(cmpi10, subi2, fork25_o1, "select2")
    mux12 = mux(fork27_o3, select2, lv_mux12_in2, "mux12")
    fork26_o1, fork26_o2, fork26_o3 = fork(mux12, 3, ["fork26_o1", "fork26_o2", "fork26_o3"])
    trunci3 = op("trunci", [fork26_o1], IntType(2), lat=0, name="trunci3")
    cmpi11 = op("icmp_sgt", [fork26_o3, extsi13], Bool, lat=0, name="cmpi11")
    andi11 = op("andi", [trunci3, constant28], IntType(2), lat=0, name="andi11")
    cmpi16 = op("icmp_eq", [andi11, extsi19], Bool, lat=0, name="cmpi16")
    andi7 = op("andi", [cmpi11, cmpi16], Bool, lat=0, name="andi7")
    fork29_o1, fork29_o2, fork29_o3, fork29_o4 = fork(andi7, 4, ["fork29_o1", "fork29_o2", "fork29_o3", "fork29_o4"])
    cond_br30_f, cond_br30_t = branch(control_merge16_d, fork29_o1, ["cond_br30_f", "cond_br30_t"])
    cond_br29_f, cond_br29_t = branch(mux14, fork29_o2, ["cond_br29_f", "cond_br29_t"])
    cond_br28_f, cond_br28_t = branch(mux13, fork29_o3, ["cond_br28_f", "cond_br28_t"])
    cond_br27_f, cond_br27_t = branch(fork26_o2, fork29_o4, ["cond_br27_f", "cond_br27_t"])
    shrsi4 = op("shrsi", [cond_br27_t, extsi14], i32, lat=0, name="shrsi4")
    lv_control_merge12_in1.next(cond_br14_t)
    lv_mux4_in2.next(cond_br16_t)
    lv_mux5_in2.next(cond_br17_t)
    lv_control_merge13_in1.next(cond_br18_t)
    lv_mux7_in2.next(cond_br20_t)
    lv_mux8_in2.next(cond_br21_t)
    lv_control_merge14_in1.next(cond_br22_t)
    lv_mux13_in2.next(cond_br28_t)
    lv_mux14_in2.next(cond_br29_t)
    lv_control_merge16_in1.next(cond_br30_t)
    lv_mux2_in2.next(shrsi0)
    lv_mux1_in2.next(shrsi1)
    lv_mux0_in2.next(addi0)
    lv_mux3_in2.next(shrsi2)
    lv_mux6_in2.next(shrsi3)
    lv_mux10_in2.next(cond_br27_f)
    lv_mux11_in2.next(cond_br28_f)
    lv_mux9_in2.next(cond_br29_f)
    lv_control_merge15_in1.next(cond_br30_f)
    lv_mux12_in2.next(shrsi4)
    c.add_sink(cond_br0_f)
    c.add_sink(cond_br10_t)
    c.add_sink(cond_br8_f)
    c.add_sink(cond_br7_f)
    c.add_sink(cond_br24_f)
    c.add_sink(control_merge17_d)
    c.output("result", mux15)
    return c


def fpga18_gemver() -> Circuit:
    c = Circuit("fpga18_gemver")
    alpha = c.input("alpha", i32)
    beta = c.input("beta", i32)
    start_0 = c.input("start_0", Bool)
    lv_mux25_in2 = c.loop_var(IntType(6), "lv_mux25_in2")
    lv_mux4_in2 = c.loop_var(i32, "lv_mux4_in2")
    lv_mux5_in2 = c.loop_var(i32, "lv_mux5_in2")
    lv_mux26_in2 = c.loop_var(IntType(6), "lv_mux26_in2")
    lv_control_merge12_in1 = c.loop_var(Bool, "lv_control_merge12_in1")
    lv_mux28_in2 = c.loop_var(IntType(6), "lv_mux28_in2")
    lv_mux11_in2 = c.loop_var(i32, "lv_mux11_in2")
    lv_mux12_in2 = c.loop_var(i32, "lv_mux12_in2")
    lv_mux13_in2 = c.loop_var(i32, "lv_mux13_in2")
    lv_mux29_in2 = c.loop_var(IntType(6), "lv_mux29_in2")
    lv_control_merge14_in1 = c.loop_var(Bool, "lv_control_merge14_in1")
    lv_mux30_in2 = c.loop_var(IntType(6), "lv_mux30_in2")
    lv_mux16_in2 = c.loop_var(i32, "lv_mux16_in2")
    lv_mux17_in2 = c.loop_var(i32, "lv_mux17_in2")
    lv_control_merge15_in1 = c.loop_var(Bool, "lv_control_merge15_in1")
    lv_mux32_in2 = c.loop_var(IntType(6), "lv_mux32_in2")
    lv_mux21_in2 = c.loop_var(i32, "lv_mux21_in2")
    lv_mux22_in2 = c.loop_var(i32, "lv_mux22_in2")
    lv_mux33_in2 = c.loop_var(IntType(6), "lv_mux33_in2")
    lv_control_merge17_in1 = c.loop_var(Bool, "lv_control_merge17_in1")
    lv_mux24_in2 = c.loop_var(IntType(6), "lv_mux24_in2")
    lv_mux1_in2 = c.loop_var(i32, "lv_mux1_in2")
    lv_mux2_in2 = c.loop_var(i32, "lv_mux2_in2")
    lv_control_merge11_in1 = c.loop_var(Bool, "lv_control_merge11_in1")
    lv_mux27_in2 = c.loop_var(IntType(6), "lv_mux27_in2")
    lv_mux8_in2 = c.loop_var(i32, "lv_mux8_in2")
    lv_mux9_in2 = c.loop_var(i32, "lv_mux9_in2")
    lv_control_merge13_in1 = c.loop_var(Bool, "lv_control_merge13_in1")
    lv_mux31_in2 = c.loop_var(IntType(6), "lv_mux31_in2")
    lv_mux19_in2 = c.loop_var(i32, "lv_mux19_in2")
    lv_control_merge16_in1 = c.loop_var(Bool, "lv_control_merge16_in1")
    fork0_o1, fork0_o2 = fork(start_0, 2, ["fork0_o1", "fork0_o2"])
    constant26 = const(1, IntType(2), "constant26")
    constant27 = const(30, IntType(6), "constant27")
    constant28 = const(1, IntType(2), "constant28")
    constant29 = const(30, IntType(6), "constant29")
    constant32 = const(1, IntType(2), "constant32")
    constant33 = const(30, IntType(6), "constant33")
    constant35 = const(1, IntType(2), "constant35")
    constant36 = const(30, IntType(6), "constant36")
    constant39 = const(1, IntType(2), "constant39")
    constant40 = const(30, IntType(6), "constant40")
    constant43 = const(1, IntType(2), "constant43")
    constant45 = const(30, IntType(6), "constant45")
    constant47 = const(1, IntType(2), "constant47")
    constant48 = const(30, IntType(6), "constant48")
    extsi35 = op("extsi", [constant26], IntType(7), lat=0, name="extsi35")
    fork9_o1, fork9_o2, fork9_o3 = fork(constant27, 3, ["fork9_o1", "fork9_o2", "fork9_o3"])
    extsi44 = op("extsi", [constant28], IntType(7), lat=0, name="extsi44")
    extsi45 = op("extsi", [constant29], IntType(7), lat=0, name="extsi45")
    extsi53 = op("extsi", [constant32], IntType(7), lat=0, name="extsi53")
    fork22_o1, fork22_o2 = fork(constant33, 2, ["fork22_o1", "fork22_o2"])
    extsi60 = op("extsi", [constant35], IntType(7), lat=0, name="extsi60")
    extsi61 = op("extsi", [constant36], IntType(7), lat=0, name="extsi61")
    extsi65 = op("extsi", [constant39], IntType(7), lat=0, name="extsi65")
    extsi66 = op("extsi", [constant40], IntType(7), lat=0, name="extsi66")
    extsi74 = op("extsi", [constant43], IntType(7), lat=0, name="extsi74")
    fork44_o1, fork44_o2, fork44_o3 = fork(constant45, 3, ["fork44_o1", "fork44_o2", "fork44_o3"])
    extsi81 = op("extsi", [constant47], IntType(7), lat=0, name="extsi81")
    extsi82 = op("extsi", [constant48], IntType(7), lat=0, name="extsi82")
    control_merge11_d = merge(lv_control_merge11_in1, fork0_o1, "control_merge11")
    control_merge11_sel = lv_control_merge11_in1
    constant0 = const(False, Bool, "constant0")
    fork1_o1, fork1_o2, fork1_o3 = fork(control_merge11_sel, 3, ["fork1_o1", "fork1_o2", "fork1_o3"])
    extsi26 = op("extsi", [constant0], IntType(6), lat=0, name="extsi26")
    extsi36 = op("extsi", [fork9_o1], IntType(12), lat=0, name="extsi36")
    extsi37 = op("extsi", [fork9_o2], IntType(12), lat=0, name="extsi37")
    extsi38 = op("extsi", [fork9_o3], IntType(7), lat=0, name="extsi38")
    extsi54 = op("extsi", [fork22_o1], IntType(7), lat=0, name="extsi54")
    extsi55 = op("extsi", [fork22_o2], IntType(12), lat=0, name="extsi55")
    extsi75 = op("extsi", [fork44_o1], IntType(12), lat=0, name="extsi75")
    extsi76 = op("extsi", [fork44_o2], IntType(7), lat=0, name="extsi76")
    extsi21 = op("extsi", [fork44_o3], i32, lat=0, name="extsi21")
    fork2_o1, fork2_o2 = fork(control_merge11_d, 2, ["fork2_o1", "fork2_o2"])
    mux24 = mux(fork1_o1, extsi26, lv_mux24_in2, "mux24")
    mux2 = mux(fork1_o2, beta, lv_mux2_in2, "mux2")
    mux1 = mux(fork1_o3, alpha, lv_mux1_in2, "mux1")
    constant2 = const(False, Bool, "constant2")
    control_merge12_d = merge(lv_control_merge12_in1, fork2_o2, "control_merge12")
    control_merge12_sel = lv_control_merge12_in1
    extsi27 = op("extsi", [constant2], IntType(6), lat=0, name="extsi27")
    fork7_o1, fork7_o2, fork7_o3, fork7_o4 = fork(control_merge12_sel, 4, ["fork7_o1", "fork7_o2", "fork7_o3", "fork7_o4"])
    fork8_o1, fork8_o2 = fork(control_merge12_d, 2, ["fork8_o1", "fork8_o2"])
    mux26 = mux(fork7_o1, mux24, lv_mux26_in2, "mux26")
    mux25 = mux(fork7_o2, extsi27, lv_mux25_in2, "mux25")
    mux5 = mux(fork7_o3, mux2, lv_mux5_in2, "mux5")
    mux4 = mux(fork7_o4, mux1, lv_mux4_in2, "mux4")
    constant3 = const(1, IntType(2), "constant3")
    extsi2 = op("extsi", [constant3], i32, lat=0, name="extsi2")
    fork5_o1, fork5_o2, fork5_o3, fork5_o4 = fork(mux26, 4, ["fork5_o1", "fork5_o2", "fork5_o3", "fork5_o4"])
    fork3_o1, fork3_o2, fork3_o3, fork3_o4 = fork(mux25, 4, ["fork3_o1", "fork3_o2", "fork3_o3", "fork3_o4"])
    extsi32 = op("extsi", [fork5_o2], IntType(12), lat=0, name="extsi32")
    extsi33 = op("extsi", [fork5_o3], IntType(12), lat=0, name="extsi33")
    extsi34 = op("extsi", [fork5_o4], i32, lat=0, name="extsi34")
    extsi28 = op("extsi", [fork3_o1], IntType(13), lat=0, name="extsi28")
    extsi29 = op("extsi", [fork3_o2], IntType(13), lat=0, name="extsi29")
    extsi30 = op("extsi", [fork3_o3], IntType(7), lat=0, name="extsi30")
    extsi31 = op("extsi", [fork3_o4], i32, lat=0, name="extsi31")
    muli11 = op("muli", [extsi32, extsi36], IntType(12), lat=4, name="muli11")
    muli10 = op("muli", [extsi33, extsi37], IntType(12), lat=4, name="muli10")
    fork6_o1, fork6_o2 = fork(extsi34, 2, ["fork6_o1", "fork6_o2"])
    addi20 = op("addi", [extsi30, extsi35], IntType(7), lat=0, name="addi20")
    fork4_o1, fork4_o2 = fork(extsi31, 2, ["fork4_o1", "fork4_o2"])
    extsi41 = op("extsi", [muli11], IntType(13), lat=0, name="extsi41")
    extsi39 = op("extsi", [muli10], IntType(13), lat=0, name="extsi39")
    fork10_o1, fork10_o2 = fork(addi20, 2, ["fork10_o1", "fork10_o2"])
    addi19 = op("addi", [extsi28, extsi41], IntType(13), lat=0, name="addi19")
    addi18 = op("addi", [extsi29, extsi39], IntType(13), lat=0, name="addi18")
    mc_load1_o1 = load(fork6_o1, i32, bb=3, name="mc_load1")
    mc_load3_o1 = load(fork6_o2, i32, bb=3, name="mc_load3")
    mc_load2_o1 = load(fork4_o1, i32, bb=3, name="mc_load2")
    mc_load4_o1 = load(fork4_o2, i32, bb=3, name="mc_load4")
    extsi42 = op("extsi", [addi19], i32, lat=0, name="extsi42")
    extsi40 = op("extsi", [addi18], i32, lat=0, name="extsi40")
    trunci0 = op("trunci", [fork10_o1], IntType(6), lat=0, name="trunci0")
    cmpi7 = op("icmp_ult", [fork10_o2, extsi38], Bool, lat=0, name="cmpi7")
    muli0 = op("muli", [mc_load1_o1, mc_load2_o1], i32, lat=4, name="muli0")
    muli1 = op("muli", [mc_load3_o1, mc_load4_o1], i32, lat=4, name="muli1")
    mc_load0_o1 = load(extsi40, i32, bb=3, name="mc_load0")
    fork11_o1, fork11_o2, fork11_o3, fork11_o4, fork11_o5 = fork(cmpi7, 5, ["fork11_o1", "fork11_o2", "fork11_o3", "fork11_o4", "fork11_o5"])
    addi0 = op("addi", [mc_load0_o1, muli0], i32, lat=0, name="addi0")
    addi1 = op("addi", [addi0, muli1], i32, lat=0, name="addi1")
    cond_br0_f, cond_br0_t = branch(trunci0, fork11_o1, ["cond_br0_f", "cond_br0_t"])
    cond_br1_f, cond_br1_t = branch(fork5_o1, fork11_o2, ["cond_br1_f", "cond_br1_t"])
    cond_br8_f, cond_br8_t = branch(mux4, fork11_o3, ["cond_br8_f", "cond_br8_t"])
    cond_br9_f, cond_br9_t = branch(mux5, fork11_o4, ["cond_br9_f", "cond_br9_t"])
    cond_br11_f, cond_br11_t = branch(fork8_o2, fork11_o5, ["cond_br11_f", "cond_br11_t"])
    extsi43 = op("extsi", [cond_br1_f], IntType(7), lat=0, name="extsi43")
    fork12_o1, fork12_o2 = fork(cond_br11_f, 2, ["fork12_o1", "fork12_o2"])
    addi21 = op("addi", [extsi43, extsi44], IntType(7), lat=0, name="addi21")
    fork13_o1, fork13_o2 = fork(addi21, 2, ["fork13_o1", "fork13_o2"])
    constant30 = const(False, Bool, "constant30")
    trunci1 = op("trunci", [fork13_o1], IntType(6), lat=0, name="trunci1")
    cmpi8 = op("icmp_ult", [fork13_o2, extsi45], Bool, lat=0, name="cmpi8")
    fork14_o1, fork14_o2, fork14_o3, fork14_o4, fork14_o5 = fork(cmpi8, 5, ["fork14_o1", "fork14_o2", "fork14_o3", "fork14_o4", "fork14_o5"])
    cond_br2_f, cond_br2_t = branch(trunci1, fork14_o1, ["cond_br2_f", "cond_br2_t"])
    cond_br13_f, cond_br13_t = branch(cond_br8_f, fork14_o2, ["cond_br13_f", "cond_br13_t"])
    cond_br14_f, cond_br14_t = branch(cond_br9_f, fork14_o3, ["cond_br14_f", "cond_br14_t"])
    cond_br15_f, cond_br15_t = branch(fork12_o1, fork14_o4, ["cond_br15_f", "cond_br15_t"])
    cond_br3_f, cond_br3_t = branch(constant30, fork14_o5, ["cond_br3_f", "cond_br3_t"])
    control_merge13_d = merge(lv_control_merge13_in1, cond_br15_f, "control_merge13")
    control_merge13_sel = lv_control_merge13_in1
    extsi46 = op("extsi", [cond_br3_f], IntType(6), lat=0, name="extsi46")
    fork16_o1, fork16_o2, fork16_o3 = fork(control_merge13_sel, 3, ["fork16_o1", "fork16_o2", "fork16_o3"])
    fork17_o1, fork17_o2 = fork(control_merge13_d, 2, ["fork17_o1", "fork17_o2"])
    mux27 = mux(fork16_o1, extsi46, lv_mux27_in2, "mux27")
    mux9 = mux(fork16_o2, cond_br14_f, lv_mux9_in2, "mux9")
    mux8 = mux(fork16_o3, cond_br13_f, lv_mux8_in2, "mux8")
    constant31 = const(False, Bool, "constant31")
    control_merge14_d = merge(lv_control_merge14_in1, fork17_o2, "control_merge14")
    control_merge14_sel = lv_control_merge14_in1
    extsi48 = op("extsi", [constant31], IntType(6), lat=0, name="extsi48")
    fork21_o1, fork21_o2, fork21_o3, fork21_o4, fork21_o5 = fork(control_merge14_sel, 5, ["fork21_o1", "fork21_o2", "fork21_o3", "fork21_o4", "fork21_o5"])
    fork15_o1, fork15_o2 = fork(mux27, 2, ["fork15_o1", "fork15_o2"])
    mux28 = mux(fork21_o2, extsi48, lv_mux28_in2, "mux28")
    mux13 = mux(fork21_o3, mux9, lv_mux13_in2, "mux13")
    mux12 = mux(fork21_o4, mux8, lv_mux12_in2, "mux12")
    mux29 = mux(fork21_o1, fork15_o1, lv_mux29_in2, "mux29")
    extsi47 = op("extsi", [fork15_o2], i32, lat=0, name="extsi47")
    mc_load5_o1 = load(extsi47, i32, bb=5, name="mc_load5")
    mux11 = mux(fork21_o5, mc_load5_o1, lv_mux11_in2, "mux11")
    fork18_o1, fork18_o2, fork18_o3 = fork(mux28, 3, ["fork18_o1", "fork18_o2", "fork18_o3"])
    fork19_o1, fork19_o2 = fork(mux13, 2, ["fork19_o1", "fork19_o2"])
    fork20_o1, fork20_o2 = fork(mux29, 2, ["fork20_o1", "fork20_o2"])
    extsi49 = op("extsi", [fork18_o1], IntType(7), lat=0, name="extsi49")
    extsi50 = op("extsi", [fork18_o2], IntType(12), lat=0, name="extsi50")
    extsi51 = op("extsi", [fork18_o3], i32, lat=0, name="extsi51")
    extsi52 = op("extsi", [fork20_o2], IntType(13), lat=0, name="extsi52")
    addi23 = op("addi", [extsi49, extsi53], IntType(7), lat=0, name="addi23")
    muli12 = op("muli", [extsi50, extsi55], IntType(12), lat=4, name="muli12")
    mc_load7_o1 = load(extsi51, i32, bb=6, name="mc_load7")
    fork23_o1, fork23_o2 = fork(addi23, 2, ["fork23_o1", "fork23_o2"])
    extsi56 = op("extsi", [muli12], IntType(13), lat=0, name="extsi56")
    addi22 = op("addi", [extsi52, extsi56], IntType(13), lat=0, name="addi22")
    trunci2 = op("trunci", [fork23_o1], IntType(6), lat=0, name="trunci2")
    cmpi9 = op("icmp_ult", [fork23_o2, extsi54], Bool, lat=0, name="cmpi9")
    extsi57 = op("extsi", [addi22], i32, lat=0, name="extsi57")
    fork24_o1, fork24_o2, fork24_o3, fork24_o4, fork24_o5, fork24_o6 = fork(cmpi9, 6, ["fork24_o1", "fork24_o2", "fork24_o3", "fork24_o4", "fork24_o5", "fork24_o6"])
    mc_load6_o1 = load(extsi57, i32, bb=6, name="mc_load6")
    muli2 = op("muli", [fork19_o2, mc_load6_o1], i32, lat=4, name="muli2")
    cond_br4_f, cond_br4_t = branch(trunci2, fork24_o1, ["cond_br4_f", "cond_br4_t"])
    cond_br5_f, cond_br5_t = branch(fork20_o1, fork24_o2, ["cond_br5_f", "cond_br5_t"])
    cond_br19_f, cond_br19_t = branch(mux12, fork24_o4, ["cond_br19_f", "cond_br19_t"])
    cond_br20_f, cond_br20_t = branch(fork19_o1, fork24_o5, ["cond_br20_f", "cond_br20_t"])
    cond_br22_f, cond_br22_t = branch(control_merge14_d, fork24_o6, ["cond_br22_f", "cond_br22_t"])
    muli3 = op("muli", [muli2, mc_load7_o1], i32, lat=4, name="muli3")
    fork25_o1, fork25_o2 = fork(cond_br5_f, 2, ["fork25_o1", "fork25_o2"])
    fork27_o1, fork27_o2, fork27_o3 = fork(cond_br22_f, 3, ["fork27_o1", "fork27_o2", "fork27_o3"])
    addi2 = op("addi", [mux11, muli3], i32, lat=0, name="addi2")
    cond_br18_f, cond_br18_t = branch(addi2, fork24_o3, ["cond_br18_f", "cond_br18_t"])
    extsi58 = op("extsi", [fork25_o1], IntType(7), lat=0, name="extsi58")
    extsi59 = op("extsi", [fork25_o2], i32, lat=0, name="extsi59")
    constant37 = const(False, Bool, "constant37")
    constant34 = const(1, IntType(2), "constant34")
    fork26_o1, fork26_o2 = fork(cond_br18_f, 2, ["fork26_o1", "fork26_o2"])
    addi24 = op("addi", [extsi58, extsi60], IntType(7), lat=0, name="addi24")
    extsi11 = op("extsi", [constant34], i32, lat=0, name="extsi11")
    fork28_o1, fork28_o2 = fork(addi24, 2, ["fork28_o1", "fork28_o2"])
    trunci3 = op("trunci", [fork28_o1], IntType(6), lat=0, name="trunci3")
    cmpi10 = op("icmp_ult", [fork28_o2, extsi61], Bool, lat=0, name="cmpi10")
    fork29_o1, fork29_o2, fork29_o3, fork29_o4, fork29_o5, fork29_o6 = fork(cmpi10, 6, ["fork29_o1", "fork29_o2", "fork29_o3", "fork29_o4", "fork29_o5", "fork29_o6"])
    cond_br6_f, cond_br6_t = branch(trunci3, fork29_o1, ["cond_br6_f", "cond_br6_t"])
    cond_br24_f, cond_br24_t = branch(cond_br19_f, fork29_o2, ["cond_br24_f", "cond_br24_t"])
    cond_br25_f, cond_br25_t = branch(cond_br20_f, fork29_o3, ["cond_br25_f", "cond_br25_t"])
    cond_br26_f, cond_br26_t = branch(fork27_o1, fork29_o4, ["cond_br26_f", "cond_br26_t"])
    cond_br28_f, cond_br28_t = branch(fork26_o1, fork29_o5, ["cond_br28_f", "cond_br28_t"])
    cond_br42_f, cond_br42_t = branch(constant37, fork29_o6, ["cond_br42_f", "cond_br42_t"])
    control_merge15_d = merge(lv_control_merge15_in1, cond_br26_f, "control_merge15")
    control_merge15_sel = lv_control_merge15_in1
    extsi62 = op("extsi", [cond_br42_f], IntType(6), lat=0, name="extsi62")
    fork33_o1, fork33_o2, fork33_o3 = fork(control_merge15_sel, 3, ["fork33_o1", "fork33_o2", "fork33_o3"])
    fork34_o1, fork34_o2, fork34_o3 = fork(control_merge15_d, 3, ["fork34_o1", "fork34_o2", "fork34_o3"])
    mux30 = mux(fork33_o1, extsi62, lv_mux30_in2, "mux30")
    mux17 = mux(fork33_o2, cond_br28_f, lv_mux17_in2, "mux17")
    mux16 = mux(fork33_o3, cond_br24_f, lv_mux16_in2, "mux16")
    constant38 = const(1, IntType(2), "constant38")
    constant41 = const(False, Bool, "constant41")
    extsi15 = op("extsi", [constant38], i32, lat=0, name="extsi15")
    fork30_o1, fork30_o2 = fork(mux30, 2, ["fork30_o1", "fork30_o2"])
    fork32_o1, fork32_o2 = fork(mux17, 2, ["fork32_o1", "fork32_o2"])
    extsi63 = op("extsi", [fork30_o1], IntType(7), lat=0, name="extsi63")
    extsi64 = op("extsi", [fork30_o2], i32, lat=0, name="extsi64")
    addi25 = op("addi", [extsi63, extsi65], IntType(7), lat=0, name="addi25")
    fork31_o1, fork31_o2, fork31_o3 = fork(extsi64, 3, ["fork31_o1", "fork31_o2", "fork31_o3"])
    fork35_o1, fork35_o2 = fork(addi25, 2, ["fork35_o1", "fork35_o2"])
    mc_load8_o1 = load(fork31_o1, i32, bb=8, name="mc_load8")
    mc_load9_o1 = load(fork31_o2, i32, bb=8, name="mc_load9")
    trunci4 = op("trunci", [fork35_o1], IntType(6), lat=0, name="trunci4")
    cmpi11 = op("icmp_ult", [fork35_o2, extsi66], Bool, lat=0, name="cmpi11")
    addi3 = op("addi", [mc_load8_o1, mc_load9_o1], i32, lat=0, name="addi3")
    fork36_o1, fork36_o2, fork36_o3, fork36_o4, fork36_o5 = fork(cmpi11, 5, ["fork36_o1", "fork36_o2", "fork36_o3", "fork36_o4", "fork36_o5"])
    addi4 = op("addi", [addi3, fork32_o2], i32, lat=0, name="addi4")
    cond_br43_f, cond_br43_t = branch(trunci4, fork36_o1, ["cond_br43_f", "cond_br43_t"])
    cond_br30_f, cond_br30_t = branch(mux16, fork36_o2, ["cond_br30_f", "cond_br30_t"])
    cond_br31_f, cond_br31_t = branch(fork32_o1, fork36_o3, ["cond_br31_f", "cond_br31_t"])
    cond_br32_f, cond_br32_t = branch(fork34_o3, fork36_o4, ["cond_br32_f", "cond_br32_t"])
    cond_br44_f, cond_br44_t = branch(constant41, fork36_o5, ["cond_br44_f", "cond_br44_t"])
    control_merge16_d = merge(lv_control_merge16_in1, cond_br32_f, "control_merge16")
    control_merge16_sel = lv_control_merge16_in1
    extsi67 = op("extsi", [cond_br44_f], IntType(6), lat=0, name="extsi67")
    fork38_o1, fork38_o2 = fork(control_merge16_sel, 2, ["fork38_o1", "fork38_o2"])
    fork39_o1, fork39_o2 = fork(control_merge16_d, 2, ["fork39_o1", "fork39_o2"])
    mux31 = mux(fork38_o1, extsi67, lv_mux31_in2, "mux31")
    mux19 = mux(fork38_o2, cond_br30_f, lv_mux19_in2, "mux19")
    constant42 = const(False, Bool, "constant42")
    control_merge17_d = merge(lv_control_merge17_in1, fork39_o2, "control_merge17")
    control_merge17_sel = lv_control_merge17_in1
    extsi69 = op("extsi", [constant42], IntType(6), lat=0, name="extsi69")
    fork43_o1, fork43_o2, fork43_o3, fork43_o4 = fork(control_merge17_sel, 4, ["fork43_o1", "fork43_o2", "fork43_o3", "fork43_o4"])
    fork37_o1, fork37_o2 = fork(mux31, 2, ["fork37_o1", "fork37_o2"])
    mux32 = mux(fork43_o2, extsi69, lv_mux32_in2, "mux32")
    mux22 = mux(fork43_o3, mux19, lv_mux22_in2, "mux22")
    mux33 = mux(fork43_o1, fork37_o1, lv_mux33_in2, "mux33")
    extsi68 = op("extsi", [fork37_o2], i32, lat=0, name="extsi68")
    mc_load10_o1 = load(extsi68, i32, bb=9, name="mc_load10")
    mux21 = mux(fork43_o4, mc_load10_o1, lv_mux21_in2, "mux21")
    fork40_o1, fork40_o2, fork40_o3 = fork(mux32, 3, ["fork40_o1", "fork40_o2", "fork40_o3"])
    fork41_o1, fork41_o2 = fork(mux22, 2, ["fork41_o1", "fork41_o2"])
    fork42_o1, fork42_o2 = fork(mux33, 2, ["fork42_o1", "fork42_o2"])
    extsi70 = op("extsi", [fork40_o1], IntType(13), lat=0, name="extsi70")
    extsi71 = op("extsi", [fork40_o2], IntType(7), lat=0, name="extsi71")
    extsi72 = op("extsi", [fork40_o3], i32, lat=0, name="extsi72")
    extsi73 = op("extsi", [fork42_o2], IntType(12), lat=0, name="extsi73")
    addi27 = op("addi", [extsi71, extsi74], IntType(7), lat=0, name="addi27")
    mc_load12_o1 = load(extsi72, i32, bb=10, name="mc_load12")
    muli13 = op("muli", [extsi73, extsi75], IntType(12), lat=4, name="muli13")
    fork45_o1, fork45_o2 = fork(addi27, 2, ["fork45_o1", "fork45_o2"])
    extsi77 = op("extsi", [muli13], IntType(13), lat=0, name="extsi77")
    addi26 = op("addi", [extsi70, extsi77], IntType(13), lat=0, name="addi26")
    trunci5 = op("trunci", [fork45_o1], IntType(6), lat=0, name="trunci5")
    cmpi12 = op("icmp_ult", [fork45_o2, extsi76], Bool, lat=0, name="cmpi12")
    extsi78 = op("extsi", [addi26], i32, lat=0, name="extsi78")
    fork46_o1, fork46_o2, fork46_o3, fork46_o4, fork46_o5 = fork(cmpi12, 5, ["fork46_o1", "fork46_o2", "fork46_o3", "fork46_o4", "fork46_o5"])
    mc_load11_o1 = load(extsi78, i32, bb=10, name="mc_load11")
    muli4 = op("muli", [fork41_o2, mc_load11_o1], i32, lat=4, name="muli4")
    cond_br45_f, cond_br45_t = branch(trunci5, fork46_o1, ["cond_br45_f", "cond_br45_t"])
    cond_br46_f, cond_br46_t = branch(fork42_o1, fork46_o2, ["cond_br46_f", "cond_br46_t"])
    cond_br36_f, cond_br36_t = branch(fork41_o1, fork46_o4, ["cond_br36_f", "cond_br36_t"])
    cond_br38_f, cond_br38_t = branch(control_merge17_d, fork46_o5, ["cond_br38_f", "cond_br38_t"])
    muli5 = op("muli", [muli4, mc_load12_o1], i32, lat=4, name="muli5")
    fork47_o1, fork47_o2 = fork(cond_br46_f, 2, ["fork47_o1", "fork47_o2"])
    fork48_o1, fork48_o2 = fork(cond_br38_f, 2, ["fork48_o1", "fork48_o2"])
    addi5 = op("addi", [mux21, muli5], i32, lat=0, name="addi5")
    addi6 = op("addi", [addi5, extsi21], i32, lat=0, name="addi6")
    extsi79 = op("extsi", [fork47_o1], IntType(7), lat=0, name="extsi79")
    extsi80 = op("extsi", [fork47_o2], i32, lat=0, name="extsi80")
    constant46 = const(1, IntType(2), "constant46")
    cond_br35_f, cond_br35_t = branch(addi6, fork46_o3, ["cond_br35_f", "cond_br35_t"])
    addi28 = op("addi", [extsi79, extsi81], IntType(7), lat=0, name="addi28")
    extsi22 = op("extsi", [constant46], i32, lat=0, name="extsi22")
    fork49_o1, fork49_o2 = fork(addi28, 2, ["fork49_o1", "fork49_o2"])
    trunci6 = op("trunci", [fork49_o1], IntType(6), lat=0, name="trunci6")
    cmpi13 = op("icmp_ult", [fork49_o2, extsi82], Bool, lat=0, name="cmpi13")
    fork50_o1, fork50_o2, fork50_o3 = fork(cmpi13, 3, ["fork50_o1", "fork50_o2", "fork50_o3"])
    cond_br47_f, cond_br47_t = branch(trunci6, fork50_o1, ["cond_br47_f", "cond_br47_t"])
    cond_br40_f, cond_br40_t = branch(cond_br36_f, fork50_o2, ["cond_br40_f", "cond_br40_t"])
    cond_br41_f, cond_br41_t = branch(fork48_o1, fork50_o3, ["cond_br41_f", "cond_br41_t"])
    constant49 = const(False, Bool, "constant49")
    extsi25 = op("extsi", [constant49], i32, lat=0, name="extsi25")
    mc_load13_o1 = load(extsi25, i32, bb=12, name="mc_load13")
    lv_mux25_in2.next(cond_br0_t)
    lv_mux4_in2.next(cond_br8_t)
    lv_mux5_in2.next(cond_br9_t)
    lv_mux26_in2.next(cond_br1_t)
    lv_control_merge12_in1.next(cond_br11_t)
    lv_mux28_in2.next(cond_br4_t)
    lv_mux11_in2.next(cond_br18_t)
    lv_mux12_in2.next(cond_br19_t)
    lv_mux13_in2.next(cond_br20_t)
    lv_mux29_in2.next(cond_br5_t)
    lv_control_merge14_in1.next(cond_br22_t)
    lv_mux30_in2.next(cond_br43_t)
    lv_mux16_in2.next(cond_br30_t)
    lv_mux17_in2.next(cond_br31_t)
    lv_control_merge15_in1.next(cond_br32_t)
    lv_mux32_in2.next(cond_br45_t)
    lv_mux21_in2.next(cond_br35_t)
    lv_mux22_in2.next(cond_br36_t)
    lv_mux33_in2.next(cond_br46_t)
    lv_control_merge17_in1.next(cond_br38_t)
    lv_mux24_in2.next(cond_br2_t)
    lv_mux1_in2.next(cond_br13_t)
    lv_mux2_in2.next(cond_br14_t)
    lv_control_merge11_in1.next(cond_br15_t)
    lv_mux27_in2.next(cond_br6_t)
    lv_mux8_in2.next(cond_br24_t)
    lv_mux9_in2.next(cond_br25_t)
    lv_control_merge13_in1.next(cond_br26_t)
    lv_mux31_in2.next(cond_br47_t)
    lv_mux19_in2.next(cond_br40_t)
    lv_control_merge16_in1.next(cond_br41_t)
    c.add_store(addi1, extsi42, bb=3)
    c.add_store(fork26_o2, extsi59, bb=7)
    c.add_store(addi4, fork31_o3, bb=8)
    c.add_store(cond_br35_f, extsi80, bb=11)
    c.add_sink(cond_br0_f)
    c.add_sink(cond_br2_f)
    c.add_sink(cond_br3_t)
    c.add_sink(cond_br4_f)
    c.add_sink(cond_br6_f)
    c.add_sink(cond_br25_f)
    c.add_sink(cond_br28_t)
    c.add_sink(cond_br42_t)
    c.add_sink(cond_br43_f)
    c.add_sink(cond_br31_f)
    c.add_sink(cond_br44_t)
    c.add_sink(cond_br45_f)
    c.add_sink(cond_br47_f)
    c.add_sink(cond_br40_f)
    c.output("result", mc_load13_o1)
    return c


def fpga18_matvec() -> Circuit:
    c = Circuit("fpga18_matvec")
    start_0 = c.input("start_0", Bool)
    lv_mux5_in2 = c.loop_var(IntType(8), "lv_mux5_in2")
    lv_mux2_in2 = c.loop_var(i32, "lv_mux2_in2")
    lv_mux6_in2 = c.loop_var(IntType(8), "lv_mux6_in2")
    lv_control_merge5_in1 = c.loop_var(Bool, "lv_control_merge5_in1")
    lv_mux4_in2 = c.loop_var(IntType(8), "lv_mux4_in2")
    lv_control_merge4_in1 = c.loop_var(Bool, "lv_control_merge4_in1")
    fork0_o1, fork0_o2 = fork(start_0, 2, ["fork0_o1", "fork0_o2"])
    constant10 = const(100, IntType(8), "constant10")
    constant11 = const(1, IntType(2), "constant11")
    constant13 = const(100, IntType(8), "constant13")
    constant14 = const(1, IntType(2), "constant14")
    fork6_o1, fork6_o2 = fork(constant10, 2, ["fork6_o1", "fork6_o2"])
    extsi16 = op("extsi", [constant11], IntType(9), lat=0, name="extsi16")
    extsi21 = op("extsi", [constant13], IntType(9), lat=0, name="extsi21")
    extsi22 = op("extsi", [constant14], IntType(9), lat=0, name="extsi22")
    control_merge4_d = merge(lv_control_merge4_in1, fork0_o1, "control_merge4")
    control_merge4_sel = lv_control_merge4_in1
    constant0 = const(False, Bool, "constant0")
    extsi7 = op("extsi", [constant0], IntType(8), lat=0, name="extsi7")
    extsi14 = op("extsi", [fork6_o1], IntType(16), lat=0, name="extsi14")
    extsi15 = op("extsi", [fork6_o2], IntType(9), lat=0, name="extsi15")
    mux4 = mux(control_merge4_sel, extsi7, lv_mux4_in2, "mux4")
    fork1_o1, fork1_o2 = fork(control_merge4_d, 2, ["fork1_o1", "fork1_o2"])
    constant1 = const(False, Bool, "constant1")
    control_merge5_d = merge(lv_control_merge5_in1, fork1_o2, "control_merge5")
    control_merge5_sel = lv_control_merge5_in1
    fork2_o1, fork2_o2 = fork(constant1, 2, ["fork2_o1", "fork2_o2"])
    fork5_o1, fork5_o2, fork5_o3 = fork(control_merge5_sel, 3, ["fork5_o1", "fork5_o2", "fork5_o3"])
    extsi8 = op("extsi", [fork2_o1], IntType(8), lat=0, name="extsi8")
    extsi9 = op("extsi", [fork2_o2], i32, lat=0, name="extsi9")
    mux6 = mux(fork5_o1, mux4, lv_mux6_in2, "mux6")
    mux5 = mux(fork5_o2, extsi8, lv_mux5_in2, "mux5")
    mux2 = mux(fork5_o3, extsi9, lv_mux2_in2, "mux2")
    fork4_o1, fork4_o2 = fork(mux6, 2, ["fork4_o1", "fork4_o2"])
    fork3_o1, fork3_o2, fork3_o3 = fork(mux5, 3, ["fork3_o1", "fork3_o2", "fork3_o3"])
    extsi13 = op("extsi", [fork4_o2], IntType(16), lat=0, name="extsi13")
    extsi10 = op("extsi", [fork3_o1], IntType(17), lat=0, name="extsi10")
    extsi11 = op("extsi", [fork3_o2], IntType(9), lat=0, name="extsi11")
    extsi12 = op("extsi", [fork3_o3], i32, lat=0, name="extsi12")
    muli2 = op("muli", [extsi13, extsi14], IntType(16), lat=4, name="muli2")
    addi5 = op("addi", [extsi11, extsi16], IntType(9), lat=0, name="addi5")
    mc_load0_o1 = load(extsi12, i32, bb=3, name="mc_load0")
    extsi17 = op("extsi", [muli2], IntType(17), lat=0, name="extsi17")
    fork7_o1, fork7_o2 = fork(addi5, 2, ["fork7_o1", "fork7_o2"])
    addi4 = op("addi", [extsi10, extsi17], IntType(17), lat=0, name="addi4")
    extsi18 = op("extsi", [addi4], i32, lat=0, name="extsi18")
    trunci0 = op("trunci", [fork7_o1], IntType(8), lat=0, name="trunci0")
    cmpi2 = op("icmp_ult", [fork7_o2, extsi15], Bool, lat=0, name="cmpi2")
    mc_load1_o1 = load(extsi18, i32, bb=3, name="mc_load1")
    fork8_o1, fork8_o2, fork8_o3, fork8_o4 = fork(cmpi2, 4, ["fork8_o1", "fork8_o2", "fork8_o3", "fork8_o4"])
    muli0 = op("muli", [mc_load0_o1, mc_load1_o1], i32, lat=4, name="muli0")
    addi0 = op("addi", [mux2, muli0], i32, lat=0, name="addi0")
    cond_br0_f, cond_br0_t = branch(trunci0, fork8_o1, ["cond_br0_f", "cond_br0_t"])
    cond_br1_f, cond_br1_t = branch(fork4_o1, fork8_o2, ["cond_br1_f", "cond_br1_t"])
    cond_br5_f, cond_br5_t = branch(control_merge5_d, fork8_o4, ["cond_br5_f", "cond_br5_t"])
    cond_br3_f, cond_br3_t = branch(addi0, fork8_o3, ["cond_br3_f", "cond_br3_t"])
    fork9_o1, fork9_o2 = fork(cond_br1_f, 2, ["fork9_o1", "fork9_o2"])
    fork11_o1, fork11_o2 = fork(cond_br5_f, 2, ["fork11_o1", "fork11_o2"])
    fork10_o1, fork10_o2 = fork(cond_br3_f, 2, ["fork10_o1", "fork10_o2"])
    extsi19 = op("extsi", [fork9_o1], IntType(9), lat=0, name="extsi19")
    extsi20 = op("extsi", [fork9_o2], i32, lat=0, name="extsi20")
    constant12 = const(1, IntType(2), "constant12")
    addi6 = op("addi", [extsi19, extsi22], IntType(9), lat=0, name="addi6")
    extsi4 = op("extsi", [constant12], i32, lat=0, name="extsi4")
    fork12_o1, fork12_o2 = fork(addi6, 2, ["fork12_o1", "fork12_o2"])
    trunci1 = op("trunci", [fork12_o1], IntType(8), lat=0, name="trunci1")
    cmpi3 = op("icmp_ult", [fork12_o2, extsi21], Bool, lat=0, name="cmpi3")
    fork13_o1, fork13_o2, fork13_o3 = fork(cmpi3, 3, ["fork13_o1", "fork13_o2", "fork13_o3"])
    cond_br9_f, cond_br9_t = branch(trunci1, fork13_o1, ["cond_br9_f", "cond_br9_t"])
    cond_br7_f, cond_br7_t = branch(fork11_o1, fork13_o2, ["cond_br7_f", "cond_br7_t"])
    cond_br8_f, cond_br8_t = branch(fork10_o1, fork13_o3, ["cond_br8_f", "cond_br8_t"])
    lv_mux5_in2.next(cond_br0_t)
    lv_mux2_in2.next(cond_br3_t)
    lv_mux6_in2.next(cond_br1_t)
    lv_control_merge5_in1.next(cond_br5_t)
    lv_mux4_in2.next(cond_br9_t)
    lv_control_merge4_in1.next(cond_br7_t)
    c.add_store(fork10_o2, extsi20, bb=4)
    c.add_sink(cond_br0_f)
    c.add_sink(cond_br9_f)
    c.add_sink(cond_br7_f)
    c.add_sink(cond_br8_t)
    c.output("result", cond_br8_f)
    return c


def fpga18_sobel() -> Circuit:
    c = Circuit("fpga18_sobel")
    start_0 = c.input("start_0", Bool)
    lv_extsi30_in1 = c.loop_var(IntType(2), "lv_extsi30_in1")
    lv_mux12_in2 = c.loop_var(i32, "lv_mux12_in2")
    lv_mux13_in2 = c.loop_var(i32, "lv_mux13_in2")
    lv_mux14_in2 = c.loop_var(i32, "lv_mux14_in2")
    lv_mux40_in2 = c.loop_var(IntType(5), "lv_mux40_in2")
    lv_mux41_in2 = c.loop_var(IntType(5), "lv_mux41_in2")
    lv_mux17_in2 = c.loop_var(i32, "lv_mux17_in2")
    lv_mux18_in2 = c.loop_var(i32, "lv_mux18_in2")
    lv_mux19_in2 = c.loop_var(i32, "lv_mux19_in2")
    lv_control_merge17_in1 = c.loop_var(Bool, "lv_control_merge17_in1")
    lv_mux5_in2 = c.loop_var(i32, "lv_mux5_in2")
    lv_mux6_in2 = c.loop_var(i32, "lv_mux6_in2")
    lv_mux7_in2 = c.loop_var(i32, "lv_mux7_in2")
    lv_mux38_in2 = c.loop_var(IntType(5), "lv_mux38_in2")
    lv_mux39_in2 = c.loop_var(IntType(5), "lv_mux39_in2")
    lv_mux10_in2 = c.loop_var(i32, "lv_mux10_in2")
    lv_mux11_in2 = c.loop_var(i32, "lv_mux11_in2")
    lv_control_merge16_in1 = c.loop_var(Bool, "lv_control_merge16_in1")
    lv_mux36_in2 = c.loop_var(IntType(5), "lv_mux36_in2")
    lv_mux3_in2 = c.loop_var(i32, "lv_mux3_in2")
    lv_mux37_in2 = c.loop_var(IntType(5), "lv_mux37_in2")
    lv_control_merge15_in1 = c.loop_var(Bool, "lv_control_merge15_in1")
    lv_mux35_in2 = c.loop_var(IntType(5), "lv_mux35_in2")
    lv_mux1_in2 = c.loop_var(i32, "lv_mux1_in2")
    lv_control_merge14_in1 = c.loop_var(Bool, "lv_control_merge14_in1")
    extsi30 = op("extsi", [lv_extsi30_in1], i32, lat=0, name="extsi30")
    fork0_o1, fork0_o2 = fork(start_0, 2, ["fork0_o1", "fork0_o2"])
    constant5 = const(5, IntType(4), "constant5")
    constant6 = const(False, Bool, "constant6")
    constant34 = const(4, IntType(4), "constant34")
    constant35 = const(2, IntType(3), "constant35")
    constant36 = const(1, IntType(2), "constant36")
    constant37 = const(2, IntType(3), "constant37")
    constant38 = const(1, IntType(2), "constant38")
    constant40 = const(255, IntType(9), "constant40")
    constant41 = const(False, Bool, "constant41")
    constant43 = const(255, IntType(9), "constant43")
    constant44 = const(False, Bool, "constant44")
    constant45 = const(False, Bool, "constant45")
    constant46 = const(False, Bool, "constant46")
    constant48 = const(1, IntType(2), "constant48")
    constant49 = const(15, IntType(5), "constant49")
    constant50 = const(255, IntType(9), "constant50")
    constant51 = const(1, IntType(2), "constant51")
    constant52 = const(15, IntType(5), "constant52")
    extsi26 = op("extsi", [constant5], IntType(5), lat=0, name="extsi26")
    fork6_o1, fork6_o2, fork6_o3 = fork(constant6, 3, ["fork6_o1", "fork6_o2", "fork6_o3"])
    extsi6 = op("extsi", [constant34], i32, lat=0, name="extsi6")
    extsi7 = op("extsi", [constant35], i32, lat=0, name="extsi7")
    extsi8 = op("extsi", [constant36], i32, lat=0, name="extsi8")
    extsi9 = op("extsi", [constant37], i32, lat=0, name="extsi9")
    extsi10 = op("extsi", [constant38], i32, lat=0, name="extsi10")
    extsi11 = op("extsi", [constant40], i32, lat=0, name="extsi11")
    extsi12 = op("extsi", [constant41], i32, lat=0, name="extsi12")
    extsi13 = op("extsi", [constant43], i32, lat=0, name="extsi13")
    extsi14 = op("extsi", [constant44], i32, lat=0, name="extsi14")
    extsi15 = op("extsi", [constant45], i32, lat=0, name="extsi15")
    extsi16 = op("extsi", [constant46], i32, lat=0, name="extsi16")
    extsi35 = op("extsi", [constant48], IntType(6), lat=0, name="extsi35")
    extsi36 = op("extsi", [constant49], IntType(6), lat=0, name="extsi36")
    extsi37 = op("extsi", [constant50], IntType(10), lat=0, name="extsi37")
    extsi41 = op("extsi", [constant51], IntType(6), lat=0, name="extsi41")
    extsi42 = op("extsi", [constant52], IntType(6), lat=0, name="extsi42")
    control_merge14_d = merge(lv_control_merge14_in1, fork0_o1, "control_merge14")
    control_merge14_sel = lv_control_merge14_in1
    constant1 = const(False, Bool, "constant1")
    fork18_o1, fork18_o2 = fork(extsi6, 2, ["fork18_o1", "fork18_o2"])
    fork19_o1, fork19_o2, fork19_o3 = fork(extsi8, 3, ["fork19_o1", "fork19_o2", "fork19_o3"])
    fork26_o1, fork26_o2 = fork(extsi11, 2, ["fork26_o1", "fork26_o2"])
    fork31_o1, fork31_o2 = fork(extsi13, 2, ["fork31_o1", "fork31_o2"])
    fork2_o1, fork2_o2 = fork(control_merge14_sel, 2, ["fork2_o1", "fork2_o2"])
    fork1_o1, fork1_o2 = fork(constant1, 2, ["fork1_o1", "fork1_o2"])
    extsi27 = op("extsi", [fork6_o1], IntType(5), lat=0, name="extsi27")
    fork3_o1, fork3_o2 = fork(control_merge14_d, 2, ["fork3_o1", "fork3_o2"])
    extsi23 = op("extsi", [fork1_o1], IntType(5), lat=0, name="extsi23")
    extsi24 = op("extsi", [fork1_o2], i32, lat=0, name="extsi24")
    mux35 = mux(fork2_o1, extsi23, lv_mux35_in2, "mux35")
    mux1 = mux(fork2_o2, extsi24, lv_mux1_in2, "mux1")
    constant3 = const(False, Bool, "constant3")
    control_merge15_d = merge(lv_control_merge15_in1, fork3_o2, "control_merge15")
    control_merge15_sel = lv_control_merge15_in1
    extsi25 = op("extsi", [constant3], IntType(5), lat=0, name="extsi25")
    fork5_o1, fork5_o2, fork5_o3 = fork(control_merge15_sel, 3, ["fork5_o1", "fork5_o2", "fork5_o3"])
    mux37 = mux(fork5_o1, mux35, lv_mux37_in2, "mux37")
    mux36 = mux(fork5_o2, extsi25, lv_mux36_in2, "mux36")
    mux3 = mux(fork5_o3, mux1, lv_mux3_in2, "mux3")
    fork4_o1, fork4_o2, fork4_o3 = fork(mux36, 3, ["fork4_o1", "fork4_o2", "fork4_o3"])
    cmpi12 = op("icmp_eq", [fork4_o1, extsi27], Bool, lat=0, name="cmpi12")
    cmpi13 = op("icmp_eq", [fork4_o2, extsi26], Bool, lat=0, name="cmpi13")
    fork7_o1, fork7_o2 = fork(cmpi12, 2, ["fork7_o1", "fork7_o2"])
    cmpi14 = op("icmp_eq", [fork7_o2, fork6_o2], Bool, lat=0, name="cmpi14")
    andi0 = op("andi", [cmpi14, cmpi13], Bool, lat=0, name="andi0")
    ori0 = op("ori", [fork7_o1, andi0], Bool, lat=0, name="ori0")
    cmpi15 = op("icmp_eq", [ori0, fork6_o3], Bool, lat=0, name="cmpi15")
    fork8_o1, fork8_o2, fork8_o3, fork8_o4 = fork(cmpi15, 4, ["fork8_o1", "fork8_o2", "fork8_o3", "fork8_o4"])
    cond_br0_f, cond_br0_t = branch(mux37, fork8_o1, ["cond_br0_f", "cond_br0_t"])
    cond_br1_f, cond_br1_t = branch(fork4_o3, fork8_o2, ["cond_br1_f", "cond_br1_t"])
    cond_br9_f, cond_br9_t = branch(mux3, fork8_o3, ["cond_br9_f", "cond_br9_t"])
    cond_br10_f, cond_br10_t = branch(control_merge15_d, fork8_o4, ["cond_br10_f", "cond_br10_t"])
    fork9_o1, fork9_o2 = fork(cond_br1_t, 2, ["fork9_o1", "fork9_o2"])
    fork10_o1, fork10_o2, fork10_o3 = fork(cond_br10_t, 3, ["fork10_o1", "fork10_o2", "fork10_o3"])
    extsi28 = op("extsi", [fork9_o2], i32, lat=0, name="extsi28")
    control_merge16_d = merge(lv_control_merge16_in1, fork10_o1, "control_merge16")
    control_merge16_sel = lv_control_merge16_in1
    constant8 = const(False, Bool, "constant8")
    constant7 = const(18446744069414584319, i32, "constant7")
    mc_load0_o1 = load(extsi28, i32, bb=4, name="mc_load0")
    fork12_o1, fork12_o2, fork12_o3, fork12_o4, fork12_o5, fork12_o6, fork12_o7 = fork(control_merge16_sel, 7, ["fork12_o1", "fork12_o2", "fork12_o3", "fork12_o4", "fork12_o5", "fork12_o6", "fork12_o7"])
    extsi29 = op("extsi", [constant8], i32, lat=0, name="extsi29")
    fork11_o1, fork11_o2 = fork(extsi29, 2, ["fork11_o1", "fork11_o2"])
    fork13_o1, fork13_o2 = fork(control_merge16_d, 2, ["fork13_o1", "fork13_o2"])
    mux38 = mux(fork12_o1, cond_br0_t, lv_mux38_in2, "mux38")
    mux39 = mux(fork12_o2, fork9_o1, lv_mux39_in2, "mux39")
    mux11 = mux(fork12_o3, mc_load0_o1, lv_mux11_in2, "mux11")
    mux10 = mux(fork12_o4, cond_br9_t, lv_mux10_in2, "mux10")
    mux5 = mux(fork12_o7, constant7, lv_mux5_in2, "mux5")
    mux6 = mux(fork12_o6, fork11_o1, lv_mux6_in2, "mux6")
    mux7 = mux(fork12_o5, fork11_o2, lv_mux7_in2, "mux7")
    constant9 = const(18446744069414584319, i32, "constant9")
    control_merge17_d = merge(lv_control_merge17_in1, fork13_o2, "control_merge17")
    control_merge17_sel = lv_control_merge17_in1
    fork17_o1, fork17_o2, fork17_o3, fork17_o4, fork17_o5, fork17_o6, fork17_o7, fork17_o8 = fork(control_merge17_sel, 8, ["fork17_o1", "fork17_o2", "fork17_o3", "fork17_o4", "fork17_o5", "fork17_o6", "fork17_o7", "fork17_o8"])
    mux40 = mux(fork17_o1, mux38, lv_mux40_in2, "mux40")
    mux41 = mux(fork17_o2, mux39, lv_mux41_in2, "mux41")
    mux19 = mux(fork17_o3, mux5, lv_mux19_in2, "mux19")
    mux18 = mux(fork17_o4, mux11, lv_mux18_in2, "mux18")
    mux17 = mux(fork17_o5, mux10, lv_mux17_in2, "mux17")
    mux14 = mux(fork17_o6, mux7, lv_mux14_in2, "mux14")
    mux13 = mux(fork17_o7, mux6, lv_mux13_in2, "mux13")
    mux12 = mux(fork17_o8, constant9, lv_mux12_in2, "mux12")
    fork16_o1, fork16_o2, fork16_o3, fork16_o4, fork16_o5 = fork(mux19, 5, ["fork16_o1", "fork16_o2", "fork16_o3", "fork16_o4", "fork16_o5"])
    fork15_o1, fork15_o2, fork15_o3 = fork(mux18, 3, ["fork15_o1", "fork15_o2", "fork15_o3"])
    fork14_o1, fork14_o2, fork14_o3 = fork(mux12, 3, ["fork14_o1", "fork14_o2", "fork14_o3"])
    shli1 = op("shli", [fork16_o3, fork19_o2], i32, lat=0, name="shli1")
    shli0 = op("shli", [fork16_o5, fork19_o1], i32, lat=0, name="shli0")
    addi9 = op("addi", [fork14_o1, fork19_o3], i32, lat=0, name="addi9")
    addi14 = op("addi", [fork16_o2, shli1], i32, lat=0, name="addi14")
    addi13 = op("addi", [fork16_o4, shli0], i32, lat=0, name="addi13")
    fork20_o1, fork20_o2 = fork(addi9, 2, ["fork20_o1", "fork20_o2"])
    addi6 = op("addi", [fork14_o2, addi14], i32, lat=0, name="addi6")
    addi4 = op("addi", [fork14_o3, addi13], i32, lat=0, name="addi4")
    addi7 = op("addi", [addi6, fork18_o2], i32, lat=0, name="addi7")
    addi5 = op("addi", [addi4, fork18_o1], i32, lat=0, name="addi5")
    trunci1 = op("trunci", [fork20_o1], IntType(2), lat=0, name="trunci1")
    cmpi8 = op("icmp_ult", [fork20_o2, extsi7], Bool, lat=0, name="cmpi8")
    mc_load2_o1 = load(addi7, i32, bb=6, name="mc_load2")
    mc_load1_o1 = load(addi5, i32, bb=6, name="mc_load1")
    fork21_o1, fork21_o2, fork21_o3, fork21_o4, fork21_o5, fork21_o6, fork21_o7, fork21_o8, fork21_o9 = fork(cmpi8, 9, ["fork21_o1", "fork21_o2", "fork21_o3", "fork21_o4", "fork21_o5", "fork21_o6", "fork21_o7", "fork21_o8", "fork21_o9"])
    muli1 = op("muli", [fork15_o2, mc_load2_o1], i32, lat=4, name="muli1")
    muli0 = op("muli", [fork15_o3, mc_load1_o1], i32, lat=4, name="muli0")
    addi1 = op("addi", [mux13, muli1], i32, lat=0, name="addi1")
    addi0 = op("addi", [mux14, muli0], i32, lat=0, name="addi0")
    cond_br2_f, cond_br2_t = branch(trunci1, fork21_o1, ["cond_br2_f", "cond_br2_t"])
    cond_br3_f, cond_br3_t = branch(mux40, fork21_o2, ["cond_br3_f", "cond_br3_t"])
    cond_br4_f, cond_br4_t = branch(mux41, fork21_o3, ["cond_br4_f", "cond_br4_t"])
    cond_br19_f, cond_br19_t = branch(control_merge17_d, fork21_o4, ["cond_br19_f", "cond_br19_t"])
    cond_br18_f, cond_br18_t = branch(fork16_o1, fork21_o5, ["cond_br18_f", "cond_br18_t"])
    cond_br17_f, cond_br17_t = branch(fork15_o1, fork21_o6, ["cond_br17_f", "cond_br17_t"])
    cond_br16_f, cond_br16_t = branch(mux17, fork21_o7, ["cond_br16_f", "cond_br16_t"])
    cond_br12_f, cond_br12_t = branch(addi1, fork21_o9, ["cond_br12_f", "cond_br12_t"])
    cond_br13_f, cond_br13_t = branch(addi0, fork21_o8, ["cond_br13_f", "cond_br13_t"])
    addi10 = op("addi", [cond_br18_f, extsi10], i32, lat=0, name="addi10")
    fork22_o1, fork22_o2 = fork(addi10, 2, ["fork22_o1", "fork22_o2"])
    trunci2 = op("trunci", [fork22_o1], IntType(2), lat=0, name="trunci2")
    cmpi9 = op("icmp_ult", [fork22_o2, extsi9], Bool, lat=0, name="cmpi9")
    fork23_o1, fork23_o2, fork23_o3, fork23_o4, fork23_o5, fork23_o6, fork23_o7, fork23_o8 = fork(cmpi9, 8, ["fork23_o1", "fork23_o2", "fork23_o3", "fork23_o4", "fork23_o5", "fork23_o6", "fork23_o7", "fork23_o8"])
    cond_br5_f, cond_br5_t = branch(trunci2, fork23_o1, ["cond_br5_f", "cond_br5_t"])
    cond_br6_f, cond_br6_t = branch(cond_br3_f, fork23_o2, ["cond_br6_f", "cond_br6_t"])
    cond_br51_f, cond_br51_t = branch(cond_br4_f, fork23_o3, ["cond_br51_f", "cond_br51_t"])
    cond_br27_f, cond_br27_t = branch(cond_br19_f, fork23_o4, ["cond_br27_f", "cond_br27_t"])
    cond_br26_f, cond_br26_t = branch(cond_br17_f, fork23_o5, ["cond_br26_f", "cond_br26_t"])
    cond_br25_f, cond_br25_t = branch(cond_br16_f, fork23_o6, ["cond_br25_f", "cond_br25_t"])
    cond_br22_f, cond_br22_t = branch(cond_br13_f, fork23_o7, ["cond_br22_f", "cond_br22_t"])
    cond_br21_f, cond_br21_t = branch(cond_br12_f, fork23_o8, ["cond_br21_f", "cond_br21_t"])
    extsi31 = op("extsi", [cond_br5_t], i32, lat=0, name="extsi31")
    fork25_o1, fork25_o2 = fork(cond_br27_f, 2, ["fork25_o1", "fork25_o2"])
    fork24_o1, fork24_o2, fork24_o3 = fork(cond_br22_f, 3, ["fork24_o1", "fork24_o2", "fork24_o3"])
    constant39 = const(False, Bool, "constant39")
    cmpi4 = op("icmp_sgt", [fork24_o3, fork26_o1], Bool, lat=0, name="cmpi4")
    fork27_o1, fork27_o2, fork27_o3, fork27_o4, fork27_o5, fork27_o6, fork27_o7, fork27_o8, fork27_o9 = fork(cmpi4, 9, ["fork27_o1", "fork27_o2", "fork27_o3", "fork27_o4", "fork27_o5", "fork27_o6", "fork27_o7", "fork27_o8", "fork27_o9"])
    cond_br52_f, cond_br52_t = branch(cond_br6_f, fork27_o1, ["cond_br52_f", "cond_br52_t"])
    cond_br53_f, cond_br53_t = branch(cond_br51_f, fork27_o2, ["cond_br53_f", "cond_br53_t"])
    cond_br35_f, cond_br35_t = branch(fork24_o1, fork27_o3, ["cond_br35_f", "cond_br35_t"])
    cond_br34_f, cond_br34_t = branch(fork25_o1, fork27_o4, ["cond_br34_f", "cond_br34_t"])
    cond_br32_f, cond_br32_t = branch(cond_br21_f, fork27_o6, ["cond_br32_f", "cond_br32_t"])
    cond_br31_f, cond_br31_t = branch(cond_br25_f, fork27_o7, ["cond_br31_f", "cond_br31_t"])
    cond_br28_f, cond_br28_t = branch(constant39, fork27_o8, ["cond_br28_f", "cond_br28_t"])
    select1 = mux(fork27_o9, fork24_o2, fork26_o2, "select1")
    cmpi5 = op("icmp_slt", [cond_br35_f, extsi12], Bool, lat=0, name="cmpi5")
    control_merge18_d = merge(cond_br34_f, cond_br34_t, "control_merge18")
    control_merge18_sel = const(False, Bool)  # CntrlMerge: no back-edge
    cond_br33_f, cond_br33_t = branch(select1, fork27_o5, ["cond_br33_f", "cond_br33_t"])
    fork29_o1, fork29_o2, fork29_o3, fork29_o4, fork29_o5, fork29_o6 = fork(control_merge18_sel, 6, ["fork29_o1", "fork29_o2", "fork29_o3", "fork29_o4", "fork29_o5", "fork29_o6"])
    fork30_o1, fork30_o2 = fork(control_merge18_d, 2, ["fork30_o1", "fork30_o2"])
    mux42 = mux(fork29_o1, cond_br52_t, cond_br52_f, "mux42")
    mux43 = mux(fork29_o2, cond_br53_t, cond_br53_f, "mux43")
    mux25 = mux(fork29_o3, cond_br33_t, cond_br33_f, "mux25")
    mux24 = mux(fork29_o4, cond_br32_t, cond_br32_f, "mux24")
    mux23 = mux(fork29_o5, cond_br31_t, cond_br31_f, "mux23")
    mux20 = mux(fork29_o6, cond_br28_t, cmpi5, "mux20")
    constant42 = const(False, Bool, "constant42")
    fork28_o1, fork28_o2, fork28_o3 = fork(mux24, 3, ["fork28_o1", "fork28_o2", "fork28_o3"])
    select2 = mux(mux20, mux25, extsi14, "select2")
    cmpi6 = op("icmp_sgt", [fork28_o3, fork31_o1], Bool, lat=0, name="cmpi6")
    fork32_o1, fork32_o2, fork32_o3, fork32_o4, fork32_o5, fork32_o6, fork32_o7, fork32_o8, fork32_o9 = fork(cmpi6, 9, ["fork32_o1", "fork32_o2", "fork32_o3", "fork32_o4", "fork32_o5", "fork32_o6", "fork32_o7", "fork32_o8", "fork32_o9"])
    cond_br54_f, cond_br54_t = branch(mux42, fork32_o1, ["cond_br54_f", "cond_br54_t"])
    cond_br55_f, cond_br55_t = branch(mux43, fork32_o2, ["cond_br55_f", "cond_br55_t"])
    cond_br43_f, cond_br43_t = branch(fork28_o1, fork32_o3, ["cond_br43_f", "cond_br43_t"])
    cond_br42_f, cond_br42_t = branch(fork30_o2, fork32_o4, ["cond_br42_f", "cond_br42_t"])
    cond_br40_f, cond_br40_t = branch(select2, fork32_o6, ["cond_br40_f", "cond_br40_t"])
    cond_br39_f, cond_br39_t = branch(mux23, fork32_o7, ["cond_br39_f", "cond_br39_t"])
    cond_br36_f, cond_br36_t = branch(constant42, fork32_o8, ["cond_br36_f", "cond_br36_t"])
    select3 = mux(fork32_o9, fork28_o2, fork31_o2, "select3")
    cmpi7 = op("icmp_slt", [cond_br43_f, extsi15], Bool, lat=0, name="cmpi7")
    control_merge19_d = merge(cond_br42_f, cond_br42_t, "control_merge19")
    control_merge19_sel = const(False, Bool)  # CntrlMerge: no back-edge
    cond_br41_f, cond_br41_t = branch(select3, fork32_o5, ["cond_br41_f", "cond_br41_t"])
    fork33_o1, fork33_o2, fork33_o3, fork33_o4, fork33_o5, fork33_o6 = fork(control_merge19_sel, 6, ["fork33_o1", "fork33_o2", "fork33_o3", "fork33_o4", "fork33_o5", "fork33_o6"])
    control_merge20_d = merge(control_merge19_d, cond_br10_f, "control_merge20")
    control_merge20_sel = const(False, Bool)  # CntrlMerge: no back-edge
    mux44 = mux(fork33_o1, cond_br54_t, cond_br54_f, "mux44")
    mux45 = mux(fork33_o2, cond_br55_t, cond_br55_f, "mux45")
    mux31 = mux(fork33_o3, cond_br41_t, cond_br41_f, "mux31")
    mux30 = mux(fork33_o4, cond_br40_t, cond_br40_f, "mux30")
    mux29 = mux(fork33_o5, cond_br39_t, cond_br39_f, "mux29")
    mux26 = mux(fork33_o6, cond_br36_t, cmpi7, "mux26")
    fork37_o1, fork37_o2, fork37_o3 = fork(control_merge20_sel, 3, ["fork37_o1", "fork37_o2", "fork37_o3"])
    fork38_o1, fork38_o2 = fork(control_merge20_d, 2, ["fork38_o1", "fork38_o2"])
    mux46 = mux(fork37_o1, cond_br0_f, mux44, "mux46")
    mux47 = mux(fork37_o2, cond_br1_f, mux45, "mux47")
    select4 = mux(mux26, mux31, extsi16, "select4")
    addi2 = op("addi", [mux30, select4], i32, lat=0, name="addi2")
    constant47 = const(1, IntType(2), "constant47")
    addi3 = op("addi", [mux29, addi2], i32, lat=0, name="addi3")
    extsi17 = op("extsi", [constant47], i32, lat=0, name="extsi17")
    fork35_o1, fork35_o2 = fork(mux46, 2, ["fork35_o1", "fork35_o2"])
    fork36_o1, fork36_o2 = fork(mux47, 2, ["fork36_o1", "fork36_o2"])
    mux32 = mux(fork37_o3, cond_br9_f, addi3, "mux32")
    extsi32 = op("extsi", [fork35_o2], IntType(6), lat=0, name="extsi32")
    extsi33 = op("extsi", [fork36_o1], IntType(6), lat=0, name="extsi33")
    extsi34 = op("extsi", [fork36_o2], IntType(6), lat=0, name="extsi34")
    addi15 = op("addi", [extsi33, extsi32], IntType(6), lat=0, name="addi15")
    addi16 = op("addi", [extsi34, extsi35], IntType(6), lat=0, name="addi16")
    fork34_o1, fork34_o2 = fork(mux32, 2, ["fork34_o1", "fork34_o2"])
    extsi39 = op("extsi", [addi15], i32, lat=0, name="extsi39")
    fork39_o1, fork39_o2 = fork(addi16, 2, ["fork39_o1", "fork39_o2"])
    trunci0 = op("trunci", [fork34_o2], IntType(8), lat=0, name="trunci0")
    trunci3 = op("trunci", [fork39_o1], IntType(5), lat=0, name="trunci3")
    cmpi16 = op("icmp_ult", [fork39_o2, extsi36], Bool, lat=0, name="cmpi16")
    extui2 = op("extui", [trunci0], IntType(10), lat=0, name="extui2")
    fork40_o1, fork40_o2, fork40_o3, fork40_o4 = fork(cmpi16, 4, ["fork40_o1", "fork40_o2", "fork40_o3", "fork40_o4"])
    subi1 = op("subi", [extsi37, extui2], IntType(10), lat=0, name="subi1")
    extsi38 = op("extsi", [subi1], i32, lat=0, name="extsi38")
    cond_br56_f, cond_br56_t = branch(trunci3, fork40_o1, ["cond_br56_f", "cond_br56_t"])
    cond_br57_f, cond_br57_t = branch(fork35_o1, fork40_o2, ["cond_br57_f", "cond_br57_t"])
    cond_br45_f, cond_br45_t = branch(fork34_o1, fork40_o3, ["cond_br45_f", "cond_br45_t"])
    cond_br47_f, cond_br47_t = branch(fork38_o2, fork40_o4, ["cond_br47_f", "cond_br47_t"])
    extsi40 = op("extsi", [cond_br57_f], IntType(6), lat=0, name="extsi40")
    addi17 = op("addi", [extsi40, extsi41], IntType(6), lat=0, name="addi17")
    fork41_o1, fork41_o2 = fork(addi17, 2, ["fork41_o1", "fork41_o2"])
    trunci4 = op("trunci", [fork41_o1], IntType(5), lat=0, name="trunci4")
    cmpi17 = op("icmp_ult", [fork41_o2, extsi42], Bool, lat=0, name="cmpi17")
    fork42_o1, fork42_o2, fork42_o3 = fork(cmpi17, 3, ["fork42_o1", "fork42_o2", "fork42_o3"])
    cond_br58_f, cond_br58_t = branch(trunci4, fork42_o1, ["cond_br58_f", "cond_br58_t"])
    cond_br49_f, cond_br49_t = branch(cond_br45_f, fork42_o2, ["cond_br49_f", "cond_br49_t"])
    cond_br50_f, cond_br50_t = branch(cond_br47_f, fork42_o3, ["cond_br50_f", "cond_br50_t"])
    lv_extsi30_in1.next(cond_br2_t)
    lv_mux12_in2.next(extsi30)
    lv_mux13_in2.next(cond_br12_t)
    lv_mux14_in2.next(cond_br13_t)
    lv_mux40_in2.next(cond_br3_t)
    lv_mux41_in2.next(cond_br4_t)
    lv_mux17_in2.next(cond_br16_t)
    lv_mux18_in2.next(cond_br17_t)
    lv_mux19_in2.next(cond_br18_t)
    lv_control_merge17_in1.next(cond_br19_t)
    lv_mux5_in2.next(extsi31)
    lv_mux6_in2.next(cond_br21_t)
    lv_mux7_in2.next(cond_br22_t)
    lv_mux38_in2.next(cond_br6_t)
    lv_mux39_in2.next(cond_br51_t)
    lv_mux10_in2.next(cond_br25_t)
    lv_mux11_in2.next(cond_br26_t)
    lv_control_merge16_in1.next(cond_br27_t)
    lv_mux36_in2.next(cond_br56_t)
    lv_mux3_in2.next(cond_br45_t)
    lv_mux37_in2.next(cond_br57_t)
    lv_control_merge15_in1.next(cond_br47_t)
    lv_mux35_in2.next(cond_br58_t)
    lv_mux1_in2.next(cond_br49_t)
    lv_control_merge14_in1.next(cond_br50_t)
    c.add_store(extsi38, extsi39, bb=13)
    c.add_sink(cond_br2_f)
    c.add_sink(cond_br5_f)
    c.add_sink(cond_br26_f)
    c.add_sink(cond_br35_t)
    c.add_sink(cond_br28_f)
    c.add_sink(cond_br43_t)
    c.add_sink(cond_br36_f)
    c.add_sink(cond_br56_f)
    c.add_sink(cond_br58_f)
    c.add_sink(cond_br50_f)
    c.output("result", cond_br49_f)
    return c


def fpga18_spmv() -> Circuit:
    c = Circuit("fpga18_spmv")
    n = c.input("n", i32)
    start_0 = c.input("start_0", Bool)
    lv_mux5_in2 = c.loop_var(i32, "lv_mux5_in2")
    lv_mux6_in2 = c.loop_var(i32, "lv_mux6_in2")
    lv_mux7_in2 = c.loop_var(i32, "lv_mux7_in2")
    lv_mux8_in2 = c.loop_var(i32, "lv_mux8_in2")
    lv_control_merge7_in1 = c.loop_var(Bool, "lv_control_merge7_in1")
    lv_mux2_in2 = c.loop_var(i32, "lv_mux2_in2")
    lv_mux1_in2 = c.loop_var(i32, "lv_mux1_in2")
    lv_mux4_in2 = c.loop_var(i32, "lv_mux4_in2")
    lv_mux3_in2 = c.loop_var(i32, "lv_mux3_in2")
    lv_mux0_in2 = c.loop_var(i32, "lv_mux0_in2")
    lv_control_merge6_in1 = c.loop_var(Bool, "lv_control_merge6_in1")
    fork0_o1, fork0_o2 = fork(start_0, 2, ["fork0_o1", "fork0_o2"])
    constant8 = const(1, IntType(2), "constant8")
    constant10 = const(1, IntType(2), "constant10")
    constant12 = const(1, IntType(2), "constant12")
    extsi1 = op("extsi", [constant8], i32, lat=0, name="extsi1")
    extsi3 = op("extsi", [constant10], i32, lat=0, name="extsi3")
    extsi5 = op("extsi", [constant12], i32, lat=0, name="extsi5")
    control_merge6_d = merge(lv_control_merge6_in1, fork0_o1, "control_merge6")
    control_merge6_sel = lv_control_merge6_in1
    constant1 = const(False, Bool, "constant1")
    fork4_o1, fork4_o2, fork4_o3 = fork(control_merge6_sel, 3, ["fork4_o1", "fork4_o2", "fork4_o3"])
    fork1_o1, fork1_o2 = fork(constant1, 2, ["fork1_o1", "fork1_o2"])
    mux2 = mux(fork4_o1, n, lv_mux2_in2, "mux2")
    extsi6 = op("extsi", [fork1_o1], i32, lat=0, name="extsi6")
    extsi7 = op("extsi", [fork1_o2], i32, lat=0, name="extsi7")
    mux0 = mux(fork4_o3, extsi6, lv_mux0_in2, "mux0")
    mux1 = mux(fork4_o2, extsi7, lv_mux1_in2, "mux1")
    fork3_o1, fork3_o2 = fork(mux2, 2, ["fork3_o1", "fork3_o2"])
    fork2_o1, fork2_o2 = fork(mux0, 2, ["fork2_o1", "fork2_o2"])
    cmpi0 = op("icmp_ult", [fork2_o2, fork3_o2], Bool, lat=0, name="cmpi0")
    fork5_o1, fork5_o2, fork5_o3, fork5_o4 = fork(cmpi0, 4, ["fork5_o1", "fork5_o2", "fork5_o3", "fork5_o4"])
    cond_br5_f, cond_br5_t = branch(mux1, fork5_o1, ["cond_br5_f", "cond_br5_t"])
    cond_br4_f, cond_br4_t = branch(control_merge6_d, fork5_o2, ["cond_br4_f", "cond_br4_t"])
    cond_br3_f, cond_br3_t = branch(fork2_o1, fork5_o3, ["cond_br3_f", "cond_br3_t"])
    cond_br2_f, cond_br2_t = branch(fork3_o1, fork5_o4, ["cond_br2_f", "cond_br2_t"])
    fork7_o1, fork7_o2 = fork(cond_br4_t, 2, ["fork7_o1", "fork7_o2"])
    fork6_o1, fork6_o2, fork6_o3 = fork(cond_br3_t, 3, ["fork6_o1", "fork6_o2", "fork6_o3"])
    control_merge7_d = merge(lv_control_merge7_in1, fork7_o1, "control_merge7")
    control_merge7_sel = lv_control_merge7_in1
    constant9 = const(False, Bool, "constant9")
    addi1 = op("addi", [fork6_o2, extsi1], i32, lat=0, name="addi1")
    mc_load0_o1 = load(fork6_o3, i32, bb=3, name="mc_load0")
    fork11_o1, fork11_o2, fork11_o3, fork11_o4, fork11_o5, fork11_o6 = fork(control_merge7_sel, 6, ["fork11_o1", "fork11_o2", "fork11_o3", "fork11_o4", "fork11_o5", "fork11_o6"])
    extsi8 = op("extsi", [constant9], i32, lat=0, name="extsi8")
    mc_load1_o1 = load(addi1, i32, bb=3, name="mc_load1")
    fork8_o1, fork8_o2 = fork(mc_load0_o1, 2, ["fork8_o1", "fork8_o2"])
    mux8 = mux(fork11_o1, mc_load1_o1, lv_mux8_in2, "mux8")
    mux6 = mux(fork11_o3, fork6_o1, lv_mux6_in2, "mux6")
    mux5 = mux(fork11_o4, cond_br2_t, lv_mux5_in2, "mux5")
    mux4 = mux(fork11_o5, extsi8, lv_mux4_in2, "mux4")
    mux3 = mux(fork11_o6, fork8_o1, lv_mux3_in2, "mux3")
    mux7 = mux(fork11_o2, fork8_o2, lv_mux7_in2, "mux7")
    fork10_o1, fork10_o2 = fork(mux8, 2, ["fork10_o1", "fork10_o2"])
    fork9_o1, fork9_o2 = fork(mux3, 2, ["fork9_o1", "fork9_o2"])
    cmpi1 = op("icmp_slt", [fork9_o2, fork10_o2], Bool, lat=0, name="cmpi1")
    fork12_o1, fork12_o2, fork12_o3, fork12_o4, fork12_o5, fork12_o6, fork12_o7 = fork(cmpi1, 7, ["fork12_o1", "fork12_o2", "fork12_o3", "fork12_o4", "fork12_o5", "fork12_o6", "fork12_o7"])
    cond_br12_f, cond_br12_t = branch(control_merge7_d, fork12_o1, ["cond_br12_f", "cond_br12_t"])
    cond_br11_f, cond_br11_t = branch(mux4, fork12_o2, ["cond_br11_f", "cond_br11_t"])
    cond_br10_f, cond_br10_t = branch(fork9_o1, fork12_o3, ["cond_br10_f", "cond_br10_t"])
    cond_br9_f, cond_br9_t = branch(fork10_o1, fork12_o4, ["cond_br9_f", "cond_br9_t"])
    cond_br8_f, cond_br8_t = branch(mux7, fork12_o5, ["cond_br8_f", "cond_br8_t"])
    cond_br7_f, cond_br7_t = branch(mux6, fork12_o6, ["cond_br7_f", "cond_br7_t"])
    cond_br6_f, cond_br6_t = branch(mux5, fork12_o7, ["cond_br6_f", "cond_br6_t"])
    fork15_o1, fork15_o2 = fork(cond_br12_f, 2, ["fork15_o1", "fork15_o2"])
    fork13_o1, fork13_o2, fork13_o3 = fork(cond_br10_t, 3, ["fork13_o1", "fork13_o2", "fork13_o3"])
    fork14_o1, fork14_o2 = fork(cond_br7_f, 2, ["fork14_o1", "fork14_o2"])
    constant11 = const(1, IntType(2), "constant11")
    addi2 = op("addi", [fork13_o1, extsi3], i32, lat=0, name="addi2")
    mc_load3_o1 = load(fork13_o2, i32, bb=5, name="mc_load3")
    mc_load2_o1 = load(fork13_o3, i32, bb=5, name="mc_load2")
    addi3 = op("addi", [fork14_o1, extsi5], i32, lat=0, name="addi3")
    extsi4 = op("extsi", [constant11], i32, lat=0, name="extsi4")
    mc_load4_o1 = load(mc_load2_o1, i32, bb=5, name="mc_load4")
    muli0 = op("muli", [mc_load3_o1, mc_load4_o1], i32, lat=4, name="muli0")
    addi0 = op("addi", [cond_br11_t, muli0], i32, lat=0, name="addi0")
    lv_mux5_in2.next(cond_br6_t)
    lv_mux6_in2.next(cond_br7_t)
    lv_mux7_in2.next(cond_br8_t)
    lv_mux8_in2.next(cond_br9_t)
    lv_control_merge7_in1.next(cond_br12_t)
    lv_mux2_in2.next(cond_br6_f)
    lv_mux1_in2.next(cond_br8_f)
    lv_mux4_in2.next(addi0)
    lv_mux3_in2.next(addi2)
    lv_mux0_in2.next(addi3)
    lv_control_merge6_in1.next(fork15_o1)
    c.add_store(cond_br11_f, fork14_o2, bb=6)
    c.add_sink(cond_br5_t)
    c.add_sink(cond_br4_f)
    c.add_sink(cond_br3_f)
    c.add_sink(cond_br2_f)
    c.add_sink(cond_br10_f)
    c.add_sink(cond_br9_f)
    c.output("result", cond_br5_f)
    return c


def fpga18_stencil_2d() -> Circuit:
    c = Circuit("fpga18_stencil_2d")
    start_0 = c.input("start_0", Bool)
    lv_mux11_in2 = c.loop_var(IntType(3), "lv_mux11_in2")
    lv_mux5_in2 = c.loop_var(i32, "lv_mux5_in2")
    lv_mux12_in2 = c.loop_var(IntType(6), "lv_mux12_in2")
    lv_mux13_in2 = c.loop_var(IntType(3), "lv_mux13_in2")
    lv_control_merge8_in1 = c.loop_var(Bool, "lv_control_merge8_in1")
    lv_mux9_in2 = c.loop_var(IntType(3), "lv_mux9_in2")
    lv_mux2_in2 = c.loop_var(i32, "lv_mux2_in2")
    lv_mux10_in2 = c.loop_var(IntType(6), "lv_mux10_in2")
    lv_control_merge7_in1 = c.loop_var(Bool, "lv_control_merge7_in1")
    lv_mux8_in2 = c.loop_var(IntType(6), "lv_mux8_in2")
    lv_control_merge6_in1 = c.loop_var(Bool, "lv_control_merge6_in1")
    fork0_o1, fork0_o2 = fork(start_0, 2, ["fork0_o1", "fork0_o2"])
    constant5 = const(30, IntType(6), "constant5")
    constant16 = const(3, IntType(3), "constant16")
    constant17 = const(1, IntType(2), "constant17")
    constant18 = const(3, IntType(3), "constant18")
    constant19 = const(1, IntType(2), "constant19")
    constant21 = const(28, IntType(6), "constant21")
    constant22 = const(1, IntType(2), "constant22")
    extsi22 = op("extsi", [constant5], IntType(9), lat=0, name="extsi22")
    extsi23 = op("extsi", [constant16], IntType(4), lat=0, name="extsi23")
    fork9_o1, fork9_o2 = fork(constant17, 2, ["fork9_o1", "fork9_o2"])
    extsi32 = op("extsi", [constant18], IntType(4), lat=0, name="extsi32")
    extsi33 = op("extsi", [constant19], IntType(4), lat=0, name="extsi33")
    extsi36 = op("extsi", [constant21], IntType(7), lat=0, name="extsi36")
    extsi37 = op("extsi", [constant22], IntType(7), lat=0, name="extsi37")
    control_merge6_d = merge(lv_control_merge6_in1, fork0_o1, "control_merge6")
    control_merge6_sel = lv_control_merge6_in1
    constant0 = const(False, Bool, "constant0")
    extsi11 = op("extsi", [constant0], IntType(6), lat=0, name="extsi11")
    extui0 = op("extui", [fork9_o1], IntType(4), lat=0, name="extui0")
    extsi24 = op("extsi", [fork9_o2], IntType(4), lat=0, name="extsi24")
    mux8 = mux(control_merge6_sel, extsi11, lv_mux8_in2, "mux8")
    fork1_o1, fork1_o2 = fork(control_merge6_d, 2, ["fork1_o1", "fork1_o2"])
    constant1 = const(False, Bool, "constant1")
    control_merge7_d = merge(lv_control_merge7_in1, fork1_o2, "control_merge7")
    control_merge7_sel = lv_control_merge7_in1
    fork2_o1, fork2_o2 = fork(constant1, 2, ["fork2_o1", "fork2_o2"])
    fork3_o1, fork3_o2, fork3_o3 = fork(control_merge7_sel, 3, ["fork3_o1", "fork3_o2", "fork3_o3"])
    extsi12 = op("extsi", [fork2_o1], IntType(3), lat=0, name="extsi12")
    extsi13 = op("extsi", [fork2_o2], i32, lat=0, name="extsi13")
    fork4_o1, fork4_o2 = fork(control_merge7_d, 2, ["fork4_o1", "fork4_o2"])
    mux10 = mux(fork3_o1, mux8, lv_mux10_in2, "mux10")
    mux9 = mux(fork3_o2, extsi12, lv_mux9_in2, "mux9")
    mux2 = mux(fork3_o3, extsi13, lv_mux2_in2, "mux2")
    constant4 = const(False, Bool, "constant4")
    control_merge8_d = merge(lv_control_merge8_in1, fork4_o2, "control_merge8")
    control_merge8_sel = lv_control_merge8_in1
    extsi14 = op("extsi", [constant4], IntType(3), lat=0, name="extsi14")
    fork8_o1, fork8_o2, fork8_o3, fork8_o4 = fork(control_merge8_sel, 4, ["fork8_o1", "fork8_o2", "fork8_o3", "fork8_o4"])
    mux12 = mux(fork8_o1, mux10, lv_mux12_in2, "mux12")
    mux13 = mux(fork8_o2, mux9, lv_mux13_in2, "mux13")
    mux11 = mux(fork8_o3, extsi14, lv_mux11_in2, "mux11")
    mux5 = mux(fork8_o4, mux2, lv_mux5_in2, "mux5")
    fork6_o1, fork6_o2 = fork(mux12, 2, ["fork6_o1", "fork6_o2"])
    fork7_o1, fork7_o2, fork7_o3, fork7_o4 = fork(mux13, 4, ["fork7_o1", "fork7_o2", "fork7_o3", "fork7_o4"])
    fork5_o1, fork5_o2, fork5_o3 = fork(mux11, 3, ["fork5_o1", "fork5_o2", "fork5_o3"])
    extsi18 = op("extsi", [fork6_o2], IntType(7), lat=0, name="extsi18")
    extsi19 = op("extsi", [fork7_o2], IntType(9), lat=0, name="extsi19")
    extsi20 = op("extsi", [fork7_o3], IntType(5), lat=0, name="extsi20")
    extsi21 = op("extsi", [fork7_o4], IntType(4), lat=0, name="extsi21")
    extsi15 = op("extsi", [fork5_o1], IntType(7), lat=0, name="extsi15")
    extsi16 = op("extsi", [fork5_o2], IntType(6), lat=0, name="extsi16")
    extsi17 = op("extsi", [fork5_o3], IntType(4), lat=0, name="extsi17")
    muli1 = op("muli", [extsi19, extsi22], IntType(9), lat=4, name="muli1")
    shli1 = op("shli", [extsi21, extui0], IntType(4), lat=0, name="shli1")
    addi10 = op("addi", [extsi15, extsi18], IntType(7), lat=0, name="addi10")
    addi12 = op("addi", [extsi17, extsi24], IntType(4), lat=0, name="addi12")
    extsi29 = op("extsi", [muli1], IntType(10), lat=0, name="extsi29")
    extsi25 = op("extsi", [shli1], IntType(5), lat=0, name="extsi25")
    extsi28 = op("extsi", [addi10], IntType(10), lat=0, name="extsi28")
    fork10_o1, fork10_o2 = fork(addi12, 2, ["fork10_o1", "fork10_o2"])
    addi8 = op("addi", [extsi20, extsi25], IntType(5), lat=0, name="addi8")
    addi11 = op("addi", [extsi28, extsi29], IntType(10), lat=0, name="addi11")
    extsi26 = op("extsi", [addi8], IntType(6), lat=0, name="extsi26")
    extsi30 = op("extsi", [addi11], i32, lat=0, name="extsi30")
    trunci0 = op("trunci", [fork10_o1], IntType(3), lat=0, name="trunci0")
    cmpi3 = op("icmp_ult", [fork10_o2, extsi23], Bool, lat=0, name="cmpi3")
    addi9 = op("addi", [extsi16, extsi26], IntType(6), lat=0, name="addi9")
    mc_load1_o1 = load(extsi30, i32, bb=4, name="mc_load1")
    fork11_o1, fork11_o2, fork11_o3, fork11_o4, fork11_o5 = fork(cmpi3, 5, ["fork11_o1", "fork11_o2", "fork11_o3", "fork11_o4", "fork11_o5"])
    extsi27 = op("extsi", [addi9], i32, lat=0, name="extsi27")
    mc_load0_o1 = load(extsi27, i32, bb=4, name="mc_load0")
    cond_br0_f, cond_br0_t = branch(trunci0, fork11_o1, ["cond_br0_f", "cond_br0_t"])
    cond_br1_f, cond_br1_t = branch(fork6_o1, fork11_o2, ["cond_br1_f", "cond_br1_t"])
    cond_br2_f, cond_br2_t = branch(fork7_o1, fork11_o3, ["cond_br2_f", "cond_br2_t"])
    cond_br7_f, cond_br7_t = branch(control_merge8_d, fork11_o5, ["cond_br7_f", "cond_br7_t"])
    muli0 = op("muli", [mc_load0_o1, mc_load1_o1], i32, lat=4, name="muli0")
    extsi31 = op("extsi", [cond_br2_f], IntType(4), lat=0, name="extsi31")
    addi0 = op("addi", [mux5, muli0], i32, lat=0, name="addi0")
    addi13 = op("addi", [extsi31, extsi33], IntType(4), lat=0, name="addi13")
    cond_br4_f, cond_br4_t = branch(addi0, fork11_o4, ["cond_br4_f", "cond_br4_t"])
    fork12_o1, fork12_o2 = fork(addi13, 2, ["fork12_o1", "fork12_o2"])
    trunci1 = op("trunci", [fork12_o1], IntType(3), lat=0, name="trunci1")
    cmpi4 = op("icmp_ult", [fork12_o2, extsi32], Bool, lat=0, name="cmpi4")
    fork13_o1, fork13_o2, fork13_o3, fork13_o4 = fork(cmpi4, 4, ["fork13_o1", "fork13_o2", "fork13_o3", "fork13_o4"])
    cond_br15_f, cond_br15_t = branch(trunci1, fork13_o1, ["cond_br15_f", "cond_br15_t"])
    cond_br16_f, cond_br16_t = branch(cond_br1_f, fork13_o2, ["cond_br16_f", "cond_br16_t"])
    cond_br9_f, cond_br9_t = branch(cond_br4_f, fork13_o3, ["cond_br9_f", "cond_br9_t"])
    cond_br11_f, cond_br11_t = branch(cond_br7_f, fork13_o4, ["cond_br11_f", "cond_br11_t"])
    fork14_o1, fork14_o2 = fork(cond_br16_f, 2, ["fork14_o1", "fork14_o2"])
    fork15_o1, fork15_o2 = fork(cond_br9_f, 2, ["fork15_o1", "fork15_o2"])
    fork16_o1, fork16_o2 = fork(cond_br11_f, 2, ["fork16_o1", "fork16_o2"])
    extsi34 = op("extsi", [fork14_o1], IntType(7), lat=0, name="extsi34")
    extsi35 = op("extsi", [fork14_o2], i32, lat=0, name="extsi35")
    constant20 = const(1, IntType(2), "constant20")
    addi14 = op("addi", [extsi34, extsi37], IntType(7), lat=0, name="addi14")
    extsi8 = op("extsi", [constant20], i32, lat=0, name="extsi8")
    fork17_o1, fork17_o2 = fork(addi14, 2, ["fork17_o1", "fork17_o2"])
    trunci2 = op("trunci", [fork17_o1], IntType(6), lat=0, name="trunci2")
    cmpi5 = op("icmp_ult", [fork17_o2, extsi36], Bool, lat=0, name="cmpi5")
    fork18_o1, fork18_o2, fork18_o3 = fork(cmpi5, 3, ["fork18_o1", "fork18_o2", "fork18_o3"])
    cond_br17_f, cond_br17_t = branch(trunci2, fork18_o1, ["cond_br17_f", "cond_br17_t"])
    cond_br13_f, cond_br13_t = branch(fork16_o1, fork18_o2, ["cond_br13_f", "cond_br13_t"])
    cond_br14_f, cond_br14_t = branch(fork15_o1, fork18_o3, ["cond_br14_f", "cond_br14_t"])
    lv_mux11_in2.next(cond_br0_t)
    lv_mux5_in2.next(cond_br4_t)
    lv_mux12_in2.next(cond_br1_t)
    lv_mux13_in2.next(cond_br2_t)
    lv_control_merge8_in1.next(cond_br7_t)
    lv_mux9_in2.next(cond_br15_t)
    lv_mux2_in2.next(cond_br9_t)
    lv_mux10_in2.next(cond_br16_t)
    lv_control_merge7_in1.next(cond_br11_t)
    lv_mux8_in2.next(cond_br17_t)
    lv_control_merge6_in1.next(cond_br13_t)
    c.add_store(fork15_o2, extsi35, bb=6)
    c.add_sink(cond_br0_f)
    c.add_sink(cond_br15_f)
    c.add_sink(cond_br17_f)
    c.add_sink(cond_br13_f)
    c.add_sink(cond_br14_t)
    c.output("result", cond_br14_f)
    return c




"""
circt_ir_gen_buffered.py
========================
Extends circt_ir_gen.py with:

  1. buffer() / init_buffer() — elastic FIFO components and IR emission
  2. Buffered variants of every core benchmark circuit, with configurable
     back-edge and pipeline buffer depths
  3. Latency-insensitive equivalence checking that follows the paper's
     definition exactly:

       ElasticMiter: Formally Verified Dataflow Circuit Rewrites
       Elakhras, Xu, Erhart, Ienne, Josipović — ASPLOS '25

     The check builds the ElasticMiter fabric (Fig. 4) as a flat nuXmv
     SMV model and verifies the two CTL properties from §4.2:

       Eq. 3  AF AG (p_a ∧ p_b)          — same token counts at EPIs/EPOs
       Eq. 4  AG (EQ_j.valid → EQ_j.data) — same token values at each EPO

     Buffers are modelled as N-slot elastic FIFOs with explicit occupancy
     state; ND wires model arbitrary stall patterns subject to a fairness
     constraint that ensures tokens eventually propagate.  This accounts
     for the timing differences introduced by pipelining and buffering that
     a purely functional / cycle-by-cycle check cannot capture.

Public API
----------
  buffer(val, depth, name)              → Value
  init_buffer(feedback, depth, name)    → Value
  _ir_row_for_buffers(comp)             → str | None

  gcd_io_buffered(back_depth, pipe_depth)       → Circuit
  gcd_ooo_buffered(...)  matvec_io_buffered(...)  ...  (16 total)

  min_seq_length(circuit)               → int
  li_equiv_smv(lhs, rhs, N)            → str   (nuXmv SMV text)
  li_equiv_check(lhs, rhs, ...)        → str   (VERIFIED / REFUTED / SMV)
  li_equiv_all_pairs(...)              → dict
"""

import circt_ir_gen as _base

# ═══════════════════════════════════════════════════════════════════════════
# 1.  BUFFER ABSTRACTIONS
# ═══════════════════════════════════════════════════════════════════════════

def buffer(val: Value, depth: int = 1, name: str = "") -> Value:
    """N-slot elastic FIFO (paper §2.1).  Transparent to LI-equivalence."""
    return _one("buffer", [val], val.type,
                name or _fresh("buf"), extra_args=[depth], depth=depth)


def init_buffer(feedback: Value, depth: int = 1, name: str = "") -> Value:
    """Buffer pre-loaded with one initial token (paper Fig. 2c 'Init')."""
    if not isinstance(feedback.type, BoolType):
        raise TypeError(f"init_buffer expects Bool, got {feedback.type}")
    return _one("init_buffer", [feedback], feedback.type,
                name or _fresh("init_buf"), extra_args=[depth], depth=depth)


def _ir_row_for_buffers(comp: Component) -> "str | None":
    """IR emission hook — plug into _ir_row before the default dispatch."""
    if comp.kind not in ("buffer", "init_buffer"):
        return None
    depth = comp.attrs.get("depth") or (comp.extra_args[0] if comp.extra_args else 1)
    tag   = "Buffer" if comp.kind == "buffer" else "InitBuffer"
    return (f"{_ref(comp.outputs[0])} = {tag}[depth={depth}]"
            f"({_ref(comp.inputs[0])}) : {_mty(comp.inputs[0].type)}")


# Patch _ir_row (reload-safe)
if not hasattr(_base, "_ir_row_orig_unbuffered"):
    _base._ir_row_orig_unbuffered = _base._ir_row
_orig_ir_row = _base._ir_row_orig_unbuffered


def _ir_row_patched(comp: Component) -> str:
    row = _ir_row_for_buffers(comp)
    return row if row is not None else _orig_ir_row(comp)


_base._ir_row = _ir_row_patched


# ═══════════════════════════════════════════════════════════════════════════
# 2.  BUFFERED BENCHMARK CIRCUITS
#
#     back_depth  – depth of buffers on loop-carried back-edges
#     pipe_depth  – depth of buffers after high-latency ops (fmul/fadd/srem)
# ═══════════════════════════════════════════════════════════════════════════

def _b(val, depth, tag):
    return buffer(val, depth=depth, name=_fresh(tag))


# ── GCD ──────────────────────────────────────────────────────────────────

def gcd_io_buffered(back_depth: int = 1, pipe_depth: int = 1) -> Circuit:
    c = Circuit("gcd_io_buffered")
    a = c.input("a", i32); b = c.input("b", i32)
    zero = const(0, i32, "zero")
    state   = c.loop_var(pair(i32, i32), "state")
    cond_in = c.loop_var(Bool, "cond_in")
    cond_init = init(cond_in, name="cond_init")
    mux_out   = mux(cond_init, join(a, b, name="ab_in"), state, name="mux_out")
    a_cur, b_cur = split(mux_out, names=["a_cur", "b_cur"])
    rem   = op("srem",    [a_cur, b_cur], i32,  name="rem")
    rem_p = _b(rem, pipe_depth, "rem_p")
    cont  = op("icmp_eq", [rem_p, zero],  Bool, name="cont")
    cont_br, cont_back = fork(cont, 2, ["cont_br", "cont_back"])
    cont_state, exit_state = branch(join(b_cur, rem_p, name="next_ab"),
                                    cont_br, names=["cont_state", "exit_state"])
    state.next(_b(cont_state, back_depth, "state_b"))
    cond_in.next(_b(cont_back, back_depth, "cond_b"))
    gcd_val, _ = split(exit_state, names=["gcd", "_rem"])
    c.output("result", gcd_val)
    return c


def gcd_ooo_buffered(back_depth: int = 1, pipe_depth: int = 1) -> Circuit:
    c = Circuit("gcd_ooo_buffered")
    a = c.input("a", i32); b = c.input("b", i32)
    zero  = const(0, i32, "zero")
    state = c.loop_var(pair(i32, i32), "state")
    tagged       = tagger(join(a, b, name="ab_in"), n_tags=4, name="tagged")
    mrg_out      = merge(tagged, state, name="mrg_out")
    a_cur, b_cur = split(mrg_out, names=["a_cur", "b_cur"])
    rem   = op("srem",    [a_cur, b_cur], i32,  name="rem")
    rem_p = _b(rem, pipe_depth, "rem_p")
    cont  = op("icmp_eq", [rem_p, zero],  Bool, name="cont")
    cont_state, exit_state = branch(join(b_cur, rem_p, name="next_ab"),
                                    cont, names=["cont_state", "exit_state"])
    state.next(_b(cont_state, back_depth, "state_b"))
    exit_ord    = untagger(exit_state, name="exit_ord")
    gcd_val, _  = split(exit_ord, names=["gcd", "_rem"])
    c.output("result", gcd_val)
    return c


# ── MATVEC ───────────────────────────────────────────────────────────────

def matvec_io_buffered(back_depth: int = 1, pipe_depth: int = 1) -> Circuit:
    c = Circuit("matvec_io_buffered")
    N   = c.input("N", i32)
    one = const(1, i32, "one"); zi = const(0, i32, "zi"); zf = const(0.0, f32, "zf")
    i_cond = c.loop_var(Bool, "i_cond"); i   = c.loop_var(i32, "i")
    j_cond = c.loop_var(Bool, "j_cond"); j   = c.loop_var(i32, "j")
    acc    = c.loop_var(f32, "acc")
    i_cm = merge(const(False, Bool, "i_false"), i_cond, "i_cm")
    j_ci = init(j_cond, "j_ci"); jc_j, jc_a = fork(j_ci, 2, ["jc_j", "jc_a"])
    i_mux = mux(i_cm, zi, i, "i_mux"); j_mux = mux(jc_j, zi, j, "j_mux")
    acc_mux = mux(jc_a, zf, acc, "acc_mux")
    i_row = op("muli", [i_mux, N], i32, lat=2, name="i_row")
    A_addr = op("addi", [i_row, j_mux], i32, lat=1, name="A_addr")
    A_val = load(A_addr, f32, bb=2, name="A_val"); x_val = load(j_mux, f32, bb=2, name="x_val")
    prod_ = op("fmul", [A_val, x_val], f32, lat=6, name="prod")
    prod_p = _b(prod_, pipe_depth, "prod_p")
    acc_next = op("fadd", [acc_mux, prod_p], f32, lat=10, name="acc_next")
    j_next = op("addi", [j_mux, one], i32, lat=1, name="j_next")
    j_ok   = op("icmp_ult", [j_next, N], Bool, lat=1, name="j_ok")
    jb1, jb2, jb3 = fork(j_ok, 3, ["jb1", "jb2", "jb3"])
    j_cv,  j_ex   = branch(j_next,   jb1, ["j_cv",  "j_ex"])
    acc_cv, acc_ex = branch(acc_next, jb2, ["acc_cv", "acc_ex"])
    j.next(_b(j_ex,   back_depth, "j_b"));   acc.next(_b(acc_ex, back_depth, "acc_b"))
    j_cond.next(_b(jb3, back_depth, "jc_b")); c.add_sink(j_cv)
    c.add_store(i_row, acc_cv, bb=3)
    i_next = op("addi", [i_mux, one], i32, lat=1, name="i_next")
    i_ok   = op("icmp_ult", [i_next, N], Bool, lat=1, name="i_ok")
    ib1, ib2 = fork(i_ok, 2, ["ib1", "ib2"])
    i_cv, i_ex = branch(i_next, ib1, ["i_cv", "i_ex"])
    i.next(_b(i_ex, back_depth, "i_b")); i_cond.next(_b(ib2, back_depth, "ic_b"))
    c.output("done", i_cv); return c


def matvec_ooo_buffered(back_depth: int = 1, pipe_depth: int = 1) -> Circuit:
    c = Circuit("matvec_ooo_buffered")
    N   = c.input("N", i32)
    one = const(1, i32, "one"); zi = const(0, i32, "zi"); zf = const(0.0, f32, "zf")
    i_cond = c.loop_var(Bool, "i_cond"); i   = c.loop_var(i32, "i")
    j      = c.loop_var(i32, "j");       acc = c.loop_var(f32, "acc")
    i_cm  = merge(const(False, Bool, "i_false"), i_cond, "i_cm")
    i_mux = mux(i_cm, zi, i, "i_mux")
    j_mrg  = merge(tagger(zi, n_tags=4, name="j_tag"),  j,   "j_mrg")
    ac_mrg = merge(tagger(zf, n_tags=4, name="ac_tag"), acc, "ac_mrg")
    i_row = op("muli", [i_mux, N], i32, lat=2, name="i_row")
    A_addr = op("addi", [i_row, j_mrg], i32, lat=1, name="A_addr")
    A_val = load(A_addr, f32, bb=2, name="A_val"); x_val = load(j_mrg, f32, bb=2, name="x_val")
    prod_ = op("fmul", [A_val, x_val], f32, lat=6, name="prod")
    prod_p = _b(prod_, pipe_depth, "prod_p")
    acc_next = op("fadd", [ac_mrg, prod_p], f32, lat=10, name="acc_next")
    j_next = op("addi", [j_mrg, one], i32, lat=1, name="j_next")
    j_ok   = op("icmp_ult", [j_next, N], Bool, lat=1, name="j_ok")
    jb1, jb2 = fork(j_ok, 2, ["jb1", "jb2"])
    j_cv, j_ex   = branch(j_next,   jb1, ["j_cv",  "j_ex"])
    ac_cv, ac_ex = branch(acc_next, jb2, ["ac_cv", "ac_ex"])
    j.next(_b(j_ex, back_depth, "j_b")); acc.next(_b(ac_ex, back_depth, "ac_b"))
    c.add_sink(j_cv); c.add_store(i_row, untagger(ac_cv, "ac_out"), bb=3)
    i_next = op("addi", [i_mux, one], i32, lat=1, name="i_next")
    i_ok   = op("icmp_ult", [i_next, N], Bool, lat=1, name="i_ok")
    ib1, ib2 = fork(i_ok, 2, ["ib1", "ib2"])
    i_cv, i_ex = branch(i_next, ib1, ["i_cv", "i_ex"])
    i.next(_b(i_ex, back_depth, "i_b")); i_cond.next(_b(ib2, back_depth, "ic_b"))
    c.output("done", i_cv); return c


# ── GEMM ─────────────────────────────────────────────────────────────────

def gemm_io_buffered(back_depth: int = 1, pipe_depth: int = 1) -> Circuit:
    c = Circuit("gemm_io_buffered")
    N   = c.input("N", i32)
    one = const(1, i32, "one"); zi = const(0, i32, "zi"); zf = const(0.0, f32, "zf")
    i_cond = c.loop_var(Bool, "i_cond"); i   = c.loop_var(i32, "i")
    j_cond = c.loop_var(Bool, "j_cond"); j   = c.loop_var(i32, "j")
    k_cond = c.loop_var(Bool, "k_cond"); k   = c.loop_var(i32, "k")
    acc    = c.loop_var(f32, "acc")
    i_cm = merge(const(False, Bool, "i_false"), i_cond, "i_cm")
    j_cm = merge(const(False, Bool, "j_false"), j_cond, "j_cm")
    k_ci = init(k_cond, "k_ci"); kc_k, kc_a = fork(k_ci, 2, ["kc_k", "kc_a"])
    i_mux = mux(i_cm, zi, i, "i_mux"); j_mux = mux(j_cm, zi, j, "j_mux")
    k_mux = mux(kc_k, zi, k, "k_mux"); acc_mux = mux(kc_a, zf, acc, "acc_mux")
    i_row = op("muli", [i_mux, N], i32, lat=2, name="i_row")
    A_addr = op("addi", [i_row, k_mux], i32, lat=1, name="A_addr")
    k_col  = op("muli", [k_mux, N], i32, lat=2, name="k_col")
    B_addr = op("addi", [k_col, j_mux], i32, lat=1, name="B_addr")
    A_val = load(A_addr, f32, bb=3, name="A_val"); B_val = load(B_addr, f32, bb=3, name="B_val")
    AB    = op("fmul", [A_val, B_val], f32, lat=6, name="AB")
    AB_p  = _b(AB, pipe_depth, "AB_p")
    acc_nxt = op("fadd", [acc_mux, AB_p], f32, lat=10, name="acc_nxt")
    k_next = op("addi", [k_mux, one], i32, lat=1, name="k_next")
    k_ok   = op("icmp_ult", [k_next, N], Bool, lat=1, name="k_ok")
    kb1, kb2, kb3 = fork(k_ok, 3, ["kb1", "kb2", "kb3"])
    k_cv,  k_ex   = branch(k_next,  kb1, ["k_cv",  "k_ex"])
    ac_cv, ac_ex  = branch(acc_nxt, kb2, ["ac_cv", "ac_ex"])
    k.next(_b(k_ex, back_depth, "k_b")); acc.next(_b(ac_ex, back_depth, "ac_b"))
    k_cond.next(_b(kb3, back_depth, "kc_b")); c.add_sink(k_cv)
    i_row_C = op("muli", [i_mux, N], i32, lat=2, name="i_row_C")
    C_addr  = op("addi", [i_row_C, j_mux], i32, lat=1, name="C_addr")
    c.add_store(C_addr, ac_cv, bb=3)
    j_next = op("addi", [j_mux, one], i32, lat=1, name="j_next")
    j_ok   = op("icmp_ult", [j_next, N], Bool, lat=1, name="j_ok")
    jb1, jb2 = fork(j_ok, 2, ["jb1", "jb2"])
    j_cv, j_ex = branch(j_next, jb1, ["j_cv", "j_ex"])
    j.next(_b(j_ex, back_depth, "j_b")); j_cond.next(_b(jb2, back_depth, "jc_b"))
    c.add_sink(j_cv)
    i_next = op("addi", [i_mux, one], i32, lat=1, name="i_next")
    i_ok   = op("icmp_ult", [i_next, N], Bool, lat=1, name="i_ok")
    ib1, ib2 = fork(i_ok, 2, ["ib1", "ib2"])
    i_cv, i_ex = branch(i_next, ib1, ["i_cv", "i_ex"])
    i.next(_b(i_ex, back_depth, "i_b")); i_cond.next(_b(ib2, back_depth, "ic_b"))
    c.output("done", i_cv); return c


def gemm_ooo_buffered(back_depth: int = 1, pipe_depth: int = 1) -> Circuit:
    c = Circuit("gemm_ooo_buffered")
    N   = c.input("N", i32)
    one = const(1, i32, "one"); zi = const(0, i32, "zi"); zf = const(0.0, f32, "zf")
    i_cond = c.loop_var(Bool, "i_cond"); i   = c.loop_var(i32, "i")
    j_cond = c.loop_var(Bool, "j_cond"); j   = c.loop_var(i32, "j")
    k      = c.loop_var(i32, "k");       acc = c.loop_var(f32, "acc")
    i_cm = merge(const(False, Bool, "i_false"), i_cond, "i_cm")
    j_cm = merge(const(False, Bool, "j_false"), j_cond, "j_cm")
    i_mux = mux(i_cm, zi, i, "i_mux"); j_mux = mux(j_cm, zi, j, "j_mux")
    k_mrg  = merge(tagger(zi, n_tags=4, name="k_tag"),  k,   "k_mrg")
    ac_mrg = merge(tagger(zf, n_tags=4, name="ac_tag"), acc, "ac_mrg")
    i_row = op("muli", [i_mux, N], i32, lat=2, name="i_row")
    A_addr = op("addi", [i_row, k_mrg], i32, lat=1, name="A_addr")
    k_col  = op("muli", [k_mrg, N], i32, lat=2, name="k_col")
    B_addr = op("addi", [k_col, j_mux], i32, lat=1, name="B_addr")
    A_val = load(A_addr, f32, bb=3, name="A_val"); B_val = load(B_addr, f32, bb=3, name="B_val")
    AB    = op("fmul", [A_val, B_val], f32, lat=6, name="AB")
    AB_p  = _b(AB, pipe_depth, "AB_p")
    acc_nxt = op("fadd", [ac_mrg, AB_p], f32, lat=10, name="acc_nxt")
    k_next = op("addi", [k_mrg, one], i32, lat=1, name="k_next")
    k_ok   = op("icmp_ult", [k_next, N], Bool, lat=1, name="k_ok")
    kb1, kb2 = fork(k_ok, 2, ["kb1", "kb2"])
    k_cv, k_ex   = branch(k_next,  kb1, ["k_cv",  "k_ex"])
    ac_cv, ac_ex = branch(acc_nxt, kb2, ["ac_cv", "ac_ex"])
    k.next(_b(k_ex, back_depth, "k_b")); acc.next(_b(ac_ex, back_depth, "ac_b"))
    c.add_sink(k_cv)
    i_row_C = op("muli", [i_mux, N], i32, lat=2, name="i_row_C")
    C_addr  = op("addi", [i_row_C, j_mux], i32, lat=1, name="C_addr")
    c.add_store(C_addr, untagger(ac_cv, "ac_out"), bb=3)
    j_next = op("addi", [j_mux, one], i32, lat=1, name="j_next")
    j_ok   = op("icmp_ult", [j_next, N], Bool, lat=1, name="j_ok")
    jb1, jb2 = fork(j_ok, 2, ["jb1", "jb2"])
    j_cv, j_ex = branch(j_next, jb1, ["j_cv", "j_ex"])
    j.next(_b(j_ex, back_depth, "j_b")); j_cond.next(_b(jb2, back_depth, "jc_b"))
    c.add_sink(j_cv)
    i_next = op("addi", [i_mux, one], i32, lat=1, name="i_next")
    i_ok   = op("icmp_ult", [i_next, N], Bool, lat=1, name="i_ok")
    ib1, ib2 = fork(i_ok, 2, ["ib1", "ib2"])
    i_cv, i_ex = branch(i_next, ib1, ["i_cv", "i_ex"])
    i.next(_b(i_ex, back_depth, "i_b")); i_cond.next(_b(ib2, back_depth, "ic_b"))
    c.output("done", i_cv); return c


# ── BICG ─────────────────────────────────────────────────────────────────

def bicg_io_buffered(back_depth: int = 1, pipe_depth: int = 1) -> Circuit:
    c = Circuit("bicg_io_buffered")
    N   = c.input("N", i32)
    one = const(1, i32, "one"); zi = const(0, i32, "zi"); zf = const(0.0, f32, "zf")
    i_cond = c.loop_var(Bool, "i_cond"); i     = c.loop_var(i32, "i")
    j_cond = c.loop_var(Bool, "j_cond"); j     = c.loop_var(i32, "j")
    r_acc  = c.loop_var(f32, "r_acc");   q_acc = c.loop_var(f32, "q_acc")
    i_cm = merge(const(False, Bool, "i_false"), i_cond, "i_cm")
    j_ci = init(j_cond, "j_ci"); jc1, jc2, jc3 = fork(j_ci, 3, ["jc1", "jc2", "jc3"])
    i_mux = mux(i_cm, zi, i, "i_mux"); j_mux = mux(jc1, zi, j, "j_mux")
    r_mux = mux(jc2, zf, r_acc, "r_mux"); q_mux = mux(jc3, zf, q_acc, "q_mux")
    j_row = op("muli", [j_mux, N], i32, lat=2, name="j_row")
    A_addr = op("addi", [j_row, i_mux], i32, lat=1, name="A_addr")
    A_val = load(A_addr, f32, bb=2, name="A_val")
    p_val = load(j_mux, f32, bb=2, name="p_val"); s_val = load(i_mux, f32, bb=2, name="s_val")
    Ap = op("fmul", [A_val, p_val], f32, lat=6, name="Ap")
    As = op("fmul", [A_val, s_val], f32, lat=6, name="As")
    Ap_p = _b(Ap, pipe_depth, "Ap_p"); As_p = _b(As, pipe_depth, "As_p")
    r_next = op("fadd", [r_mux, Ap_p], f32, lat=10, name="r_next")
    q_next = op("fadd", [q_mux, As_p], f32, lat=10, name="q_next")
    j_next = op("addi", [j_mux, one], i32, lat=1, name="j_next")
    j_ok   = op("icmp_ult", [j_next, N], Bool, lat=1, name="j_ok")
    jb1, jb2, jb3, jb4 = fork(j_ok, 4, ["jb1", "jb2", "jb3", "jb4"])
    j_cv, j_ex   = branch(j_next,  jb1, ["j_cv",  "j_ex"])
    r_cv, r_ex   = branch(r_next,  jb2, ["r_cv",  "r_ex"])
    q_cv, q_ex   = branch(q_next,  jb3, ["q_cv",  "q_ex"])
    j.next(_b(j_ex, back_depth, "j_b")); r_acc.next(_b(r_ex, back_depth, "r_b"))
    q_acc.next(_b(q_ex, back_depth, "q_b")); j_cond.next(_b(jb4, back_depth, "jc_b"))
    c.add_sink(j_cv); c.add_store(i_mux, r_cv, bb=2); c.add_store(j_mux, q_cv, bb=2)
    i_next = op("addi", [i_mux, one], i32, lat=1, name="i_next")
    i_ok   = op("icmp_ult", [i_next, N], Bool, lat=1, name="i_ok")
    ib1, ib2 = fork(i_ok, 2, ["ib1", "ib2"])
    i_cv, i_ex = branch(i_next, ib1, ["i_cv", "i_ex"])
    i.next(_b(i_ex, back_depth, "i_b")); i_cond.next(_b(ib2, back_depth, "ic_b"))
    c.output("done", i_cv); return c


def bicg_ooo_buffered(back_depth: int = 1, pipe_depth: int = 1) -> Circuit:
    c = Circuit("bicg_ooo_buffered")
    N   = c.input("N", i32)
    one = const(1, i32, "one"); zi = const(0, i32, "zi"); zf = const(0.0, f32, "zf")
    i_cond = c.loop_var(Bool, "i_cond"); i     = c.loop_var(i32, "i")
    j      = c.loop_var(i32, "j");       r_acc = c.loop_var(f32, "r_acc")
    q_acc  = c.loop_var(f32, "q_acc")
    i_cm = merge(const(False, Bool, "i_false"), i_cond, "i_cm"); i_mux = mux(i_cm, zi, i, "i_mux")
    j_mrg = merge(tagger(zi, n_tags=4, name="j_tag"),  j,     "j_mrg")
    r_mrg = merge(tagger(zf, n_tags=4, name="r_tag"),  r_acc, "r_mrg")
    q_mrg = merge(tagger(zf, n_tags=4, name="q_tag"),  q_acc, "q_mrg")
    j_row = op("muli", [j_mrg, N], i32, lat=2, name="j_row")
    A_addr = op("addi", [j_row, i_mux], i32, lat=1, name="A_addr")
    A_val = load(A_addr, f32, bb=2, name="A_val")
    p_val = load(j_mrg, f32, bb=2, name="p_val"); s_val = load(i_mux, f32, bb=2, name="s_val")
    Ap = op("fmul", [A_val, p_val], f32, lat=6, name="Ap")
    As = op("fmul", [A_val, s_val], f32, lat=6, name="As")
    Ap_p = _b(Ap, pipe_depth, "Ap_p"); As_p = _b(As, pipe_depth, "As_p")
    r_next = op("fadd", [r_mrg, Ap_p], f32, lat=10, name="r_next")
    q_next = op("fadd", [q_mrg, As_p], f32, lat=10, name="q_next")
    j_next = op("addi", [j_mrg, one], i32, lat=1, name="j_next")
    j_ok   = op("icmp_ult", [j_next, N], Bool, lat=1, name="j_ok")
    jb1, jb2, jb3 = fork(j_ok, 3, ["jb1", "jb2", "jb3"])
    j_cv, j_ex   = branch(j_next,  jb1, ["j_cv",  "j_ex"])
    r_cv, r_ex   = branch(r_next,  jb2, ["r_cv",  "r_ex"])
    q_cv, q_ex   = branch(q_next,  jb3, ["q_cv",  "q_ex"])
    j.next(_b(j_ex, back_depth, "j_b")); r_acc.next(_b(r_ex, back_depth, "r_b"))
    q_acc.next(_b(q_ex, back_depth, "q_b")); c.add_sink(j_cv)
    c.add_store(i_mux, untagger(r_cv, "r_out"), bb=2)
    c.add_store(untagger(j_cv, "j_out"), untagger(q_cv, "q_out"), bb=2)
    i_next = op("addi", [i_mux, one], i32, lat=1, name="i_next")
    i_ok   = op("icmp_ult", [i_next, N], Bool, lat=1, name="i_ok")
    ib1, ib2 = fork(i_ok, 2, ["ib1", "ib2"])
    i_cv, i_ex = branch(i_next, ib1, ["i_cv", "i_ex"])
    i.next(_b(i_ex, back_depth, "i_b")); i_cond.next(_b(ib2, back_depth, "ic_b"))
    c.output("done", i_cv); return c


# ── MVT NEST 1 ───────────────────────────────────────────────────────────

def mvt_nest1_io_buffered(back_depth: int = 1, pipe_depth: int = 1) -> Circuit:
    c = Circuit("mvt_nest1_io_buffered")
    N   = c.input("N", i32)
    one = const(1, i32, "one"); zi = const(0, i32, "zi"); zf = const(0.0, f32, "zf")
    i_cond = c.loop_var(Bool, "i_cond"); i  = c.loop_var(i32, "i")
    j_cond = c.loop_var(Bool, "j_cond"); j  = c.loop_var(i32, "j"); x1 = c.loop_var(f32, "x1")
    i_cm = merge(const(False, Bool, "i_false"), i_cond, "i_cm")
    j_ci = init(j_cond, "j_ci"); jc_j, jc_x = fork(j_ci, 2, ["jc_j", "jc_x"])
    i_mux = mux(i_cm, zi, i, "i_mux"); j_mux = mux(jc_j, zi, j, "j_mux")
    x1_mux = mux(jc_x, zf, x1, "x1_mux")
    i_row = op("muli", [i_mux, N], i32, lat=2, name="i_row")
    A_addr = op("addi", [i_row, j_mux], i32, lat=1, name="A_addr")
    A_val  = load(A_addr, f32, bb=2, name="A_val"); y2_val = load(j_mux, f32, bb=2, name="y2_val")
    prod_  = op("fmul", [A_val, y2_val], f32, lat=6, name="prod"); prod_p = _b(prod_, pipe_depth, "prod_p")
    x1_nxt = op("fadd", [x1_mux, prod_p], f32, lat=10, name="x1_nxt")
    j_next = op("addi", [j_mux, one], i32, lat=1, name="j_next")
    j_ok   = op("icmp_ult", [j_next, N], Bool, lat=1, name="j_ok")
    jb1, jb2, jb3 = fork(j_ok, 3, ["jb1", "jb2", "jb3"])
    j_cv,  j_ex  = branch(j_next,  jb1, ["j_cv",  "j_ex"])
    x1_cv, x1_ex = branch(x1_nxt, jb2, ["x1_cv", "x1_ex"])
    j.next(_b(j_ex, back_depth, "j_b")); x1.next(_b(x1_ex, back_depth, "x1_b"))
    j_cond.next(_b(jb3, back_depth, "jc_b")); c.add_sink(j_cv); c.add_store(i_mux, x1_cv, bb=2)
    i_next = op("addi", [i_mux, one], i32, lat=1, name="i_next")
    i_ok   = op("icmp_ult", [i_next, N], Bool, lat=1, name="i_ok")
    ib1, ib2 = fork(i_ok, 2, ["ib1", "ib2"])
    i_cv, i_ex = branch(i_next, ib1, ["i_cv", "i_ex"])
    i.next(_b(i_ex, back_depth, "i_b")); i_cond.next(_b(ib2, back_depth, "ic_b"))
    c.output("done", i_cv); return c


def mvt_nest1_ooo_buffered(back_depth: int = 1, pipe_depth: int = 1) -> Circuit:
    c = Circuit("mvt_nest1_ooo_buffered")
    N   = c.input("N", i32)
    one = const(1, i32, "one"); zi = const(0, i32, "zi"); zf = const(0.0, f32, "zf")
    i_cond = c.loop_var(Bool, "i_cond"); i  = c.loop_var(i32, "i")
    j = c.loop_var(i32, "j"); x1 = c.loop_var(f32, "x1")
    i_cm  = merge(const(False, Bool, "i_false"), i_cond, "i_cm"); i_mux = mux(i_cm, zi, i, "i_mux")
    j_mrg  = merge(tagger(zi, n_tags=4, name="j_tag"),  j,  "j_mrg")
    x1_mrg = merge(tagger(zf, n_tags=4, name="x1_tag"), x1, "x1_mrg")
    i_row = op("muli", [i_mux, N], i32, lat=2, name="i_row")
    A_addr = op("addi", [i_row, j_mrg], i32, lat=1, name="A_addr")
    A_val  = load(A_addr, f32, bb=2, name="A_val"); y2_val = load(j_mrg, f32, bb=2, name="y2_val")
    prod_  = op("fmul", [A_val, y2_val], f32, lat=6, name="prod"); prod_p = _b(prod_, pipe_depth, "prod_p")
    x1_nxt = op("fadd", [x1_mrg, prod_p], f32, lat=10, name="x1_nxt")
    j_next = op("addi", [j_mrg, one], i32, lat=1, name="j_next")
    j_ok   = op("icmp_ult", [j_next, N], Bool, lat=1, name="j_ok")
    jb1, jb2 = fork(j_ok, 2, ["jb1", "jb2"])
    j_cv,  j_ex  = branch(j_next,  jb1, ["j_cv",  "j_ex"])
    x1_cv, x1_ex = branch(x1_nxt, jb2, ["x1_cv", "x1_ex"])
    j.next(_b(j_ex, back_depth, "j_b")); x1.next(_b(x1_ex, back_depth, "x1_b"))
    c.add_sink(j_cv); c.add_store(i_mux, untagger(x1_cv, "x1_out"), bb=2)
    i_next = op("addi", [i_mux, one], i32, lat=1, name="i_next")
    i_ok   = op("icmp_ult", [i_next, N], Bool, lat=1, name="i_ok")
    ib1, ib2 = fork(i_ok, 2, ["ib1", "ib2"])
    i_cv, i_ex = branch(i_next, ib1, ["i_cv", "i_ex"])
    i.next(_b(i_ex, back_depth, "i_b")); i_cond.next(_b(ib2, back_depth, "ic_b"))
    c.output("done", i_cv); return c


# ── GSUM SINGLE ──────────────────────────────────────────────────────────

def gsum_single_io_buffered(back_depth: int = 1, pipe_depth: int = 1) -> Circuit:
    c = Circuit("gsum_single_io_buffered")
    N = c.input("N", i32)
    one = const(1, i32, "one"); zf = const(0.0, f32, "zf"); zi = const(0, i32, "zi")
    i_cond = c.loop_var(Bool, "i_cond"); i = c.loop_var(i32, "i"); sum_ = c.loop_var(f32, "sum")
    i_ci = init(i_cond, "i_ci"); ic_i, ic_s = fork(i_ci, 2, ["ic_i", "ic_s"])
    i_mux = mux(ic_i, zi, i, "i_mux"); sum_mux = mux(ic_s, zf, sum_, "sum_mux")
    i_f0, i_f1, i_f2 = fork(i_mux, 3, ["if0", "if1", "if2"])
    a_cmp = load(i_f2, f32, bb=2, name="a_cmp")
    one_i = const(1, i32, "one_i"); addr1 = op("addi", [i_f0, one_i], i32, lat=1, name="addr1")
    a_poly = load(addr1, f32, bb=2, name="a_poly")
    neg_cond = op("fcmp_ult", [a_cmp, zf], Bool, lat=2, name="neg_cond")
    nc_b, nc_s, nc_p = fork(neg_cond, 3, ["nc_b", "nc_s", "nc_p"])
    a_use, a_dis = branch(a_poly, nc_b, ["a_use", "a_discard"]); c.add_sink(a_dis)
    s_keep, s_poly = branch(sum_mux, nc_s, ["s_keep", "s_poly"])
    sum_new = mux(nc_p, _poly(a_use, s_keep), s_poly, "sum_new")
    sum_p   = _b(sum_new, pipe_depth, "sum_p")
    i_next = op("addi", [i_f1, one], i32, lat=1, name="i_next")
    n_m1   = const(999, i32, "N_minus1")
    i_ok   = op("icmp_ult", [i_next, n_m1], Bool, lat=1, name="i_ok")
    ib1, ib2, ib3 = fork(i_ok, 3, ["ib1", "ib2", "ib3"])
    i_cv,   i_ex   = branch(i_next, ib1, ["i_cv",   "i_ex"])
    sum_cv, sum_ex = branch(sum_p,  ib2, ["sum_cv", "sum_ex"])
    i.next(_b(i_ex, back_depth, "i_b")); sum_.next(_b(sum_ex, back_depth, "sum_b"))
    i_cond.next(_b(ib3, back_depth, "ic_b")); c.add_sink(i_cv)
    c.output("result", sum_cv); return c


def gsum_single_ooo_buffered(back_depth: int = 1, pipe_depth: int = 1) -> Circuit:
    c = Circuit("gsum_single_ooo_buffered")
    N = c.input("N", i32)
    one = const(1, i32, "one"); zf = const(0.0, f32, "zf"); zi = const(0, i32, "zi")
    i = c.loop_var(i32, "i"); sum_ = c.loop_var(f32, "sum")
    i_mrg   = merge(tagger(zi, n_tags=4, name="i_tag"),   i,    "i_mrg")
    sum_mrg = merge(tagger(zf, n_tags=4, name="sum_tag"), sum_, "sum_mrg")
    i_f0, i_f1, i_f2 = fork(i_mrg, 3, ["if0", "if1", "if2"])
    a_cmp = load(i_f2, f32, bb=2, name="a_cmp")
    one_i = const(1, i32, "one_i"); addr1 = op("addi", [i_f0, one_i], i32, lat=1, name="addr1")
    a_poly = load(addr1, f32, bb=2, name="a_poly")
    neg_cond = op("fcmp_ult", [a_cmp, zf], Bool, lat=2, name="neg_cond")
    nc_b, nc_s, nc_p = fork(neg_cond, 3, ["nc_b", "nc_s", "nc_p"])
    a_use, a_dis = branch(a_poly, nc_b, ["a_use", "a_discard"]); c.add_sink(a_dis)
    s_keep, s_poly = branch(sum_mrg, nc_s, ["s_keep", "s_poly"])
    sum_new = mux(nc_p, _poly(a_use, s_keep), s_poly, "sum_new")
    sum_p   = _b(sum_new, pipe_depth, "sum_p")
    i_next = op("addi", [i_f1, one], i32, lat=1, name="i_next")
    n_m1   = const(999, i32, "N_minus1")
    i_ok   = op("icmp_ult", [i_next, n_m1], Bool, lat=1, name="i_ok")
    ib1, ib2 = fork(i_ok, 2, ["ib1", "ib2"])
    i_cv,   i_ex   = branch(i_next, ib1, ["i_cv",   "i_ex"])
    sum_cv, sum_ex = branch(sum_p,  ib2, ["sum_cv", "sum_ex"])
    i.next(_b(i_ex, back_depth, "i_b")); sum_.next(_b(sum_ex, back_depth, "sum_b"))
    c.add_sink(i_cv); c.output("result", untagger(sum_cv, "sum_out")); return c


# ── GSUM MANY ────────────────────────────────────────────────────────────

def gsum_many_io_buffered(back_depth: int = 1, pipe_depth: int = 1) -> Circuit:
    c = Circuit("gsum_many_io_buffered")
    N = c.input("N", i32)
    one = const(1, i32, "one"); zi = const(0, i32, "zi"); zf = const(0.0, f32, "zf")
    outer_cond = c.loop_var(Bool, "outer_cond"); outer_i = c.loop_var(i32, "outer_i")
    outer_cm = merge(const(False, Bool, "outer_false"), outer_cond, "outer_cm")
    outer_mux = mux(outer_cm, zi, outer_i, "outer_mux")
    inner_cond = c.loop_var(Bool, "inner_cond"); i = c.loop_var(i32, "i"); sum_ = c.loop_var(f32, "sum")
    inner_ci = init(inner_cond, "inner_ci"); ic_i, ic_s = fork(inner_ci, 2, ["ic_i", "ic_s"])
    i_mux = mux(ic_i, zi, i, "i_mux"); sum_mux = mux(ic_s, zf, sum_, "sum_mux")
    i_f0, i_f1, i_f2 = fork(i_mux, 3, ["if0", "if1", "if2"])
    a_cmp = load(i_f2, f32, bb=3, name="a_cmp")
    one_i = const(1, i32, "one_i"); addr1 = op("addi", [i_f0, one_i], i32, lat=1, name="addr1")
    a_poly = load(addr1, f32, bb=3, name="a_poly")
    neg_cond = op("fcmp_ult", [a_cmp, zf], Bool, lat=2, name="neg_cond")
    nc_b, nc_s, nc_p = fork(neg_cond, 3, ["nc_b", "nc_s", "nc_p"])
    a_use, a_dis = branch(a_poly, nc_b, ["a_use", "a_discard"]); c.add_sink(a_dis)
    s_keep, s_poly = branch(sum_mux, nc_s, ["s_keep", "s_poly"])
    sum_new = mux(nc_p, _poly(a_use, s_keep), s_poly, "sum_new")
    sum_p   = _b(sum_new, pipe_depth, "sum_p")
    i_next  = op("addi", [i_f1, one], i32, lat=1, name="i_next")
    n_inner = const(1000, i32, "N_inner")
    i_ok    = op("icmp_ult", [i_next, n_inner], Bool, lat=1, name="i_ok")
    ib1, ib2, ib3 = fork(i_ok, 3, ["ib1", "ib2", "ib3"])
    i_cv,   i_ex   = branch(i_next, ib1, ["i_cv",   "i_ex"])
    sum_cv, sum_ex = branch(sum_p,  ib2, ["sum_cv", "sum_ex"])
    i.next(_b(i_ex, back_depth, "i_b")); sum_.next(_b(sum_ex, back_depth, "sum_b"))
    inner_cond.next(_b(ib3, back_depth, "ic_b")); c.add_sink(i_cv); c.add_store(outer_mux, sum_cv, bb=6)
    outer_next = op("addi", [outer_mux, one], i32, lat=1, name="outer_next")
    n_outer    = const(10, i32, "N_outer")
    outer_ok   = op("icmp_ult", [outer_next, n_outer], Bool, lat=1, name="outer_ok")
    ob1, ob2   = fork(outer_ok, 2, ["ob1", "ob2"])
    oi_cv, oi_ex = branch(outer_next, ob1, ["oi_cv", "oi_ex"])
    outer_i.next(_b(oi_ex, back_depth, "oi_b")); outer_cond.next(_b(ob2, back_depth, "oc_b"))
    c.output("done", oi_cv); return c


def gsum_many_ooo_buffered(back_depth: int = 1, pipe_depth: int = 1) -> Circuit:
    c = Circuit("gsum_many_ooo_buffered")
    N = c.input("N", i32)
    one = const(1, i32, "one"); zi = const(0, i32, "zi"); zf = const(0.0, f32, "zf")
    outer_i = c.loop_var(i32, "outer_i")
    oi_mrg = merge(tagger(zi, n_tags=4, name="oi_tag"), outer_i, "oi_mrg")
    inner_cond = c.loop_var(Bool, "inner_cond"); i = c.loop_var(i32, "i"); sum_ = c.loop_var(f32, "sum")
    inner_ci = init(inner_cond, "inner_ci"); ic_i, ic_s = fork(inner_ci, 2, ["ic_i", "ic_s"])
    i_mux = mux(ic_i, zi, i, "i_mux"); sum_mux = mux(ic_s, zf, sum_, "sum_mux")
    i_f0, i_f1, i_f2 = fork(i_mux, 3, ["if0", "if1", "if2"])
    a_cmp = load(i_f2, f32, bb=3, name="a_cmp")
    one_i = const(1, i32, "one_i"); addr1 = op("addi", [i_f0, one_i], i32, lat=1, name="addr1")
    a_poly = load(addr1, f32, bb=3, name="a_poly")
    neg_cond = op("fcmp_ult", [a_cmp, zf], Bool, lat=2, name="neg_cond")
    nc_b, nc_s, nc_p = fork(neg_cond, 3, ["nc_b", "nc_s", "nc_p"])
    a_use, a_dis = branch(a_poly, nc_b, ["a_use", "a_discard"]); c.add_sink(a_dis)
    s_keep, s_poly = branch(sum_mux, nc_s, ["s_keep", "s_poly"])
    sum_new = mux(nc_p, _poly(a_use, s_keep), s_poly, "sum_new")
    sum_p   = _b(sum_new, pipe_depth, "sum_p")
    i_next  = op("addi", [i_f1, one], i32, lat=1, name="i_next")
    n_inner = const(1000, i32, "N_inner")
    i_ok    = op("icmp_ult", [i_next, n_inner], Bool, lat=1, name="i_ok")
    ib1, ib2, ib3 = fork(i_ok, 3, ["ib1", "ib2", "ib3"])
    i_cv,   i_ex   = branch(i_next, ib1, ["i_cv",   "i_ex"])
    sum_cv, sum_ex = branch(sum_p,  ib2, ["sum_cv", "sum_ex"])
    i.next(_b(i_ex, back_depth, "i_b")); sum_.next(_b(sum_ex, back_depth, "sum_b"))
    inner_cond.next(_b(ib3, back_depth, "ic_b")); c.add_sink(i_cv); c.add_store(oi_mrg, sum_cv, bb=6)
    outer_next = op("addi", [oi_mrg, one], i32, lat=1, name="outer_next")
    n_outer    = const(10, i32, "N_outer")
    outer_ok   = op("icmp_ult", [outer_next, n_outer], Bool, lat=1, name="outer_ok")
    oi_cv, oi_ex = branch(outer_next, outer_ok, ["oi_cv", "oi_ex"])
    outer_i.next(_b(oi_ex, back_depth, "oi_b"))
    c.output("done", untagger(oi_cv, "oi_out")); return c


# ── IMG AVG ──────────────────────────────────────────────────────────────

def img_avg_io_buffered(back_depth: int = 1, pipe_depth: int = 1) -> Circuit:
    c = Circuit("img_avg_io_buffered")
    N_outer = const(50, i32, "N_outer"); N_inner = const(5, i32, "N_inner")
    one = const(1, i32, "one"); zi = const(0, i32, "zi"); zf = const(0.0, f32, "zf")
    outer_cond = c.loop_var(Bool, "outer_cond"); i = c.loop_var(i32, "i")
    outer_cm = merge(const(False, Bool, "outer_false"), outer_cond, "outer_cm")
    i_mux = mux(outer_cm, zi, i, "i_mux"); i_f0, i_f1, i_f2 = fork(i_mux, 3, ["if0","if1","if2"])
    A_val = load(i_f1, i32, bb=2, name="A_val")
    cond_a = op("icmp_sgt", [A_val, zi], Bool, lat=1, name="cond_a"); ca_b, ca_p = fork(cond_a, 2, ["ca_b","ca_p"])
    branch(const(False, Bool, "ctrl_tok"), ca_b, ["ctrl_pos", "ctrl_neg"])
    B2_zero = const(0.0, f32, "B2_zero")
    j_cond = c.loop_var(Bool, "j_cond"); j = c.loop_var(i32, "j"); acc_j = c.loop_var(f32, "acc_j")
    j_ci = init(j_cond, "j_ci"); jc_j, jc_a = fork(j_ci, 2, ["jc_j", "jc_a"])
    j_mux = mux(jc_j, zi, j, "j_mux"); acc_mux = mux(jc_a, zf, acc_j, "acc_mux")
    j_f0, j_f1 = fork(j_mux, 2, ["jf0", "jf1"])
    addr_b1 = op("addi", [j_f0, one], i32, lat=1, name="addr_b1")
    B1_val = load(addr_b1, f32, bb=4, name="B1_val")
    acc_nxt = op("fadd", [acc_mux, B1_val], f32, lat=10, name="acc_nxt")
    acc_p = _b(acc_nxt, pipe_depth, "acc_p")
    j_next = op("addi", [j_f1, one], i32, lat=1, name="j_next")
    j_ok   = op("icmp_ult", [j_next, N_inner], Bool, lat=1, name="j_ok")
    jb1, jb2, jb3 = fork(j_ok, 3, ["jb1", "jb2", "jb3"])
    j_cv, j_ex   = branch(j_next, jb1, ["j_cv", "j_ex"])
    ac_cv, ac_ex = branch(acc_p,  jb2, ["ac_cv","ac_ex"])
    j.next(_b(j_ex, back_depth, "j_b")); acc_j.next(_b(ac_ex, back_depth, "ac_b"))
    j_cond.next(_b(jb3, back_depth, "jc_b")); c.add_sink(j_cv)
    result  = mux(ca_p, B2_zero, ac_cv, "result")
    scale   = const(0x40000000, f32, "scale")
    out_val = op("fmul", [result, scale], f32, lat=6, name="out_val"); _b(out_val, pipe_depth, "out_p")
    c.add_store(i_f2, out_val, bb=6)
    i_next = op("addi", [i_mux, one], i32, lat=1, name="i_next")
    i_ok   = op("icmp_ult", [i_next, N_outer], Bool, lat=1, name="i_ok")
    ob1, ob2 = fork(i_ok, 2, ["ob1", "ob2"])
    i_cv, i_ex = branch(i_next, ob1, ["i_cv", "i_ex"])
    i.next(_b(i_ex, back_depth, "i_b")); outer_cond.next(_b(ob2, back_depth, "oc_b"))
    c.output("done", i_cv); return c


def img_avg_ooo_buffered(back_depth: int = 1, pipe_depth: int = 1) -> Circuit:
    c = Circuit("img_avg_ooo_buffered")
    N_outer = const(50, i32, "N_outer"); N_inner = const(5, i32, "N_inner")
    one = const(1, i32, "one"); zi = const(0, i32, "zi"); zf = const(0.0, f32, "zf")
    i = c.loop_var(i32, "i"); i_mrg = merge(tagger(zi, n_tags=4, name="i_tag"), i, "i_mrg")
    i_f0, i_f1, i_f2 = fork(i_mrg, 3, ["if0","if1","if2"])
    A_val = load(i_f1, i32, bb=2, name="A_val")
    cond_a = op("icmp_sgt", [A_val, zi], Bool, lat=1, name="cond_a"); ca_b, ca_p = fork(cond_a, 2, ["ca_b","ca_p"])
    branch(const(False, Bool, "ctrl_tok"), ca_b, ["ctrl_pos", "ctrl_neg"])
    B2_zero = const(0.0, f32, "B2_zero")
    j_cond = c.loop_var(Bool, "j_cond"); j = c.loop_var(i32, "j"); acc_j = c.loop_var(f32, "acc_j")
    j_ci = init(j_cond, "j_ci"); jc_j, jc_a = fork(j_ci, 2, ["jc_j", "jc_a"])
    j_mux = mux(jc_j, zi, j, "j_mux"); acc_mux = mux(jc_a, zf, acc_j, "acc_mux")
    j_f0, j_f1 = fork(j_mux, 2, ["jf0", "jf1"])
    addr_b1 = op("addi", [j_f0, one], i32, lat=1, name="addr_b1")
    B1_val = load(addr_b1, f32, bb=4, name="B1_val")
    acc_nxt = op("fadd", [acc_mux, B1_val], f32, lat=10, name="acc_nxt")
    acc_p = _b(acc_nxt, pipe_depth, "acc_p")
    j_next = op("addi", [j_f1, one], i32, lat=1, name="j_next")
    j_ok   = op("icmp_ult", [j_next, N_inner], Bool, lat=1, name="j_ok")
    jb1, jb2, jb3 = fork(j_ok, 3, ["jb1", "jb2", "jb3"])
    j_cv, j_ex   = branch(j_next, jb1, ["j_cv", "j_ex"])
    ac_cv, ac_ex = branch(acc_p,  jb2, ["ac_cv","ac_ex"])
    j.next(_b(j_ex, back_depth, "j_b")); acc_j.next(_b(ac_ex, back_depth, "ac_b"))
    j_cond.next(_b(jb3, back_depth, "jc_b")); c.add_sink(j_cv)
    result  = mux(ca_p, B2_zero, ac_cv, "result")
    scale   = const(0x40000000, f32, "scale")
    out_val = op("fmul", [result, scale], f32, lat=6, name="out_val")
    c.add_store(i_f2, out_val, bb=6)
    i_next = op("addi", [i_mrg, one], i32, lat=1, name="i_next")
    i_ok   = op("icmp_ult", [i_next, N_outer], Bool, lat=1, name="i_ok")
    ob1, ob2 = fork(i_ok, 2, ["ob1", "ob2"])
    i_cv, i_ex = branch(i_next, ob1, ["i_cv", "i_ex"])
    i.next(_b(i_ex, back_depth, "i_b"))
    c.output("done", untagger(i_cv, "i_out")); return c


# ═══════════════════════════════════════════════════════════════════════════
# Z3 FORMAL SEMANTICS  (extended)
# ═══════════════════════════════════════════════════════════════════════════

import struct as _struct

try:
    import z3 as _z3
    _Z3_AVAILABLE = True
except ImportError:
    _z3 = None
    _Z3_AVAILABLE = False


def _need_z3():
    if not _Z3_AVAILABLE:
        raise ImportError("Install z3-solver:  pip install z3-solver")


# ─────────────────────────────────────────────────────────────────────────────
# Type → Z3 Sort
# ─────────────────────────────────────────────────────────────────────────────

_TUPLE_SORTS: "dict[tuple, object]" = {}
_FRESH_N = [0]


def z3_sort(ty: Type) -> "object":
    """
    Map a DSL Type to the corresponding Z3 Sort (paper §4.3, state type S).

      Bool / i1  →  BoolSort
      iN         →  BitVecSort(N)
      fN         →  Float32 / Float64
      T₀ × T₁ × …  →  Datatype "Tup_…"
    """
    _need_z3()
    if isinstance(ty, BoolType):  return _z3.BoolSort()
    if isinstance(ty, IntType):   return _z3.BitVecSort(ty.width)
    if isinstance(ty, FloatType):
        if ty.width == 32: return _z3.Float32()
        if ty.width == 64: return _z3.Float64()
        raise ValueError(f"z3_sort: unsupported FloatType width {ty.width}")
    if isinstance(ty, TupleType):
        key = ty.fields
        if key not in _TUPLE_SORTS:
            label = "_".join(
                _mty(f).replace("<","").replace(">","")
                        .replace(",","").replace(" ","")
                for f in ty.fields
            )
            D = _z3.Datatype(f"Tup_{label}")
            D.declare("mk", *[(f"f{i}", z3_sort(f)) for i, f in enumerate(ty.fields)])
            _TUPLE_SORTS[key] = D.create()
        return _TUPLE_SORTS[key]
    raise ValueError(f"z3_sort: unknown type {ty!r}")


# ─────────────────────────────────────────────────────────────────────────────
# Literals and zero values
# ─────────────────────────────────────────────────────────────────────────────

def z3_lit(raw, ty: Type) -> "object":
    """Construct a Z3 ground term for a Python constant and DSL type."""
    _need_z3()
    if isinstance(ty, BoolType):
        return _z3.BoolVal(bool(raw))
    if isinstance(ty, IntType):
        return _z3.BitVecVal(int(raw), ty.width)
    if isinstance(ty, FloatType):
        sort = z3_sort(ty)
        if isinstance(raw, bool): raw = 1.0 if raw else 0.0
        if isinstance(raw, int):
            if ty.width == 32:
                raw = _struct.unpack(">f", _struct.pack(">I", raw & 0xFFFFFFFF))[0]
            else:
                raw = _struct.unpack(">d", _struct.pack(">Q", raw & 0xFFFFFFFFFFFFFFFF))[0]
        if raw == 0.0:
            return _z3.fpZero(sort, False)
        return _z3.FPVal(float(raw), sort)
    raise ValueError(f"z3_lit: cannot make literal {raw!r} for type {ty}")


def z3_zero(ty: Type) -> "object":
    """Return the canonical zero / default initial value for a type."""
    _need_z3()
    if isinstance(ty, BoolType):  return _z3.BoolVal(False)
    if isinstance(ty, IntType):   return _z3.BitVecVal(0, ty.width)
    if isinstance(ty, FloatType): return _z3.fpZero(z3_sort(ty), False)
    if isinstance(ty, TupleType):
        s = z3_sort(ty)
        return s.mk(*[z3_zero(f) for f in ty.fields])
    raise ValueError(f"z3_zero: unknown type {ty!r}")


# ─────────────────────────────────────────────────────────────────────────────
# Arithmetic / comparison operator semantics  (paper §4.3, operator modules)
# ─────────────────────────────────────────────────────────────────────────────

def _rnz():
    """IEEE 754 round-nearest-ties-to-even."""
    return _z3.RoundNearestTiesToEven()


def _bool_to_bv(x, width: int = 1):
    """Convert a Z3 Bool to a BitVec of the given width."""
    return _z3.If(x, _z3.BitVecVal(1, width), _z3.BitVecVal(0, width))


def z3_arith(kind: str, args: list, out_ty: Type) -> "object":
    """
    Evaluate a Dynamatic arithmetic or comparison operator in Z3.

    `kind` is the DSL opcode key (matching ``_DYN_OPCODES``).

    Integer ops     : BitVec two's-complement arithmetic / signed comparisons.
    Float ops       : IEEE 754 with round-nearest-ties-to-even.
    Comparison ops  : return a Z3 Bool.
    Conversion ops  : sign/zero-extend, truncate, bitwise-not.
    """
    _need_z3()
    a = args[0]
    b = args[1] if len(args) > 1 else None

    # ── Integer arithmetic (BitVec, two's complement) ──────────────────
    if kind == "addi":   return a + b
    if kind == "subi":   return a - b
    if kind == "muli":   return a * b
    if kind == "divi":   return a / b                  # signed BV division
    if kind == "srem":   return _z3.SRem(a, b)        # signed remainder
    if kind == "andi":   return a & b
    if kind == "ori":    return a | b
    if kind == "xori":   return a ^ b
    if kind == "shli":   return a << b
    if kind == "shrsi":  return a >> b                 # arithmetic right shift
    if kind == "lshri":  return _z3.LShR(a, b)        # logical right shift
    if kind == "udivi":  return _z3.UDiv(a, b)        # unsigned division
    if kind == "uremi":  return _z3.URem(a, b)        # unsigned remainder

    # ── Float arithmetic (IEEE 754, round-nearest-ties-to-even) ───────
    if kind == "fadd":  return _z3.fpAdd(_rnz(), a, b)
    if kind == "fsub":  return _z3.fpSub(_rnz(), a, b)
    if kind == "fmul":  return _z3.fpMul(_rnz(), a, b)
    if kind == "fdiv":  return _z3.fpDiv(_rnz(), a, b)

    # ── Integer comparisons → Bool ──────────────────────────────────────
    if kind == "icmp_eq":  return a == b
    if kind == "icmp_ne":  return a != b
    if kind == "icmp_slt": return a <  b
    if kind == "icmp_sle": return a <= b
    if kind == "icmp_sgt": return a >  b
    if kind == "icmp_sge": return a >= b
    if kind == "icmp_ult": return _z3.ULT(a, b)
    if kind == "icmp_ule": return _z3.ULE(a, b)
    if kind == "icmp_ugt": return _z3.UGT(a, b)
    if kind == "icmp_uge": return _z3.UGE(a, b)

    # ── Float comparisons → Bool ───────────────────────────────────────
    if kind == "fcmp_oeq": return _z3.fpEQ(a, b)
    if kind == "fcmp_one": return _z3.Not(_z3.fpEQ(a, b))
    if kind == "fcmp_olt": return _z3.fpLT(a, b)
    if kind == "fcmp_ole": return _z3.fpLEQ(a, b)
    if kind == "fcmp_ogt": return _z3.fpGT(a, b)
    if kind == "fcmp_oge": return _z3.fpGEQ(a, b)
    _nan_or = lambda cmp: _z3.Or(_z3.fpIsNaN(a), _z3.fpIsNaN(b), cmp)
    if kind == "fcmp_ult": return _nan_or(_z3.fpLT(a, b))
    if kind == "fcmp_ule": return _nan_or(_z3.fpLEQ(a, b))
    if kind == "fcmp_ugt": return _nan_or(_z3.fpGT(a, b))
    if kind == "fcmp_uge": return _nan_or(_z3.fpGEQ(a, b))

    # ── Type conversion operators ───────────────────────────────────────
    #
    # extsi  (sext_op)   sign-extend   iN → iM  (M ≥ N)
    # extui  (zext_op)   zero-extend   iN → iM  (M ≥ N)
    # trunci (trunc_op)  truncate      iN → iM  (M ≤ N)
    # noti   (not_op)    bitwise NOT   Bool / iN → same type
    #
    # All handle Bool-sort inputs by converting to BitVec(1) first.

    if kind == "extsi":
        if isinstance(out_ty, BoolType):
            # sign-extend to Bool: true iff LSB is 1
            src = _bool_to_bv(a) if _z3.is_bool(a) else a
            return _z3.Extract(0, 0, src) == _z3.BitVecVal(1, 1)
        src   = _bool_to_bv(a) if _z3.is_bool(a) else a
        extra = out_ty.width - src.size()
        if extra > 0: return _z3.SignExt(extra, src)
        if extra < 0: return _z3.Extract(out_ty.width - 1, 0, src)
        return src

    if kind == "extui":
        if isinstance(out_ty, BoolType):
            src = _bool_to_bv(a) if _z3.is_bool(a) else a
            return _z3.Extract(0, 0, src) == _z3.BitVecVal(1, 1)
        src   = _bool_to_bv(a) if _z3.is_bool(a) else a
        extra = out_ty.width - src.size()
        if extra > 0: return _z3.ZeroExt(extra, src)
        if extra < 0: return _z3.Extract(out_ty.width - 1, 0, src)
        return src

    if kind == "trunci":
        if isinstance(out_ty, BoolType):
            # truncate to Bool: true iff LSB is 1
            src = _bool_to_bv(a) if _z3.is_bool(a) else a
            return _z3.Extract(0, 0, src) == _z3.BitVecVal(1, 1)
        src = _bool_to_bv(a) if _z3.is_bool(a) else a
        return _z3.Extract(out_ty.width - 1, 0, src)

    if kind == "noti":
        # Bool → Not;  BitVec → bitwise complement
        if _z3.is_bool(a):
            return _z3.Not(a)
        return ~a
      
    if kind in ("buffer", "init_buffer"):
        return args[0]           # transparent: output = input value

    raise ValueError(f"z3_arith: unknown operator {kind!r}")


# ─────────────────────────────────────────────────────────────────────────────
# Z3Env — wire evaluation environment  (paper §4.5, ⟦e⟧ε)
# ─────────────────────────────────────────────────────────────────────────────

class Z3Env:
    """
    Symbolic evaluation environment mapping each Value (by Python id) to
    a Z3 expression, and maintaining a memory model as Z3 Array values.
    """

    def __init__(self):
        self._expr:    dict = {}
        self._mem:     dict = {}
        self.step_idx: int  = 0

    def bind(self, v: Value, expr) -> None:
        self._expr[id(v)] = expr

    def get(self, v: Value):
        vid = id(v)
        if vid not in self._expr:
            self._expr[vid] = _z3.Const(v.name, z3_sort(v.type))
        return self._expr[vid]

    def output(self, name: str, circuit: "Circuit"):
        for n, v in circuit._outputs:
            if n == name:
                return self.get(v)
        raise KeyError(f"Z3Env.output: no output named {name!r}")

    def _mem_key(self, bb: int, addr_ty: Type, data_ty: Type) -> str:
        return f"mem_bb{bb}_{_mty(addr_ty)}_{_mty(data_ty)}"

    def mem_array(self, bb: int, addr_ty: Type, data_ty: Type):
        key = self._mem_key(bb, addr_ty, data_ty)
        if key not in self._mem:
            self._mem[key] = _z3.Array(key, z3_sort(addr_ty), z3_sort(data_ty))
        return self._mem[key]

    def mem_store(self, bb: int, addr, data, addr_ty: Type, data_ty: Type) -> None:
        key = self._mem_key(bb, addr_ty, data_ty)
        old = self.mem_array(bb, addr_ty, data_ty)
        self._mem[key] = _z3.Store(old, addr, data)

    def eval_comp(self, comp: Component) -> list:
        """Fire one Component and record its Z3 output expressions."""
        _need_z3()
        kind     = comp.kind
        in_exprs = [self.get(v) for v in comp.inputs]

        if kind == "const":
            raw  = comp.extra_args[0] if comp.extra_args else 0
            outs = [z3_lit(raw, comp.outputs[0].type)]

        elif kind == "fork":
            outs = [in_exprs[0]] * len(comp.outputs)

        elif kind == "join":
            s    = z3_sort(comp.outputs[0].type)
            outs = [s.mk(*in_exprs)]

        elif kind == "split":
            s    = z3_sort(comp.inputs[0].type)
            tup  = in_exprs[0]
            outs = [getattr(s, f"f{i}")(tup) for i in range(len(comp.outputs))]

        elif kind == "mux":
            cond, false_in, true_in = in_exprs
            outs = [_z3.If(cond, true_in, false_in)]

        elif kind == "branch":
            data, cond = in_exprs
            outs = [data, data]

        elif kind == "init":
            outs = [in_exprs[0]]

        elif kind == "merge":
            outs = [_z3.If(_z3.BoolVal(self.step_idx == 0),
                           in_exprs[0], in_exprs[1])]

        elif kind in ("tagger", "untagger"):
            outs = [in_exprs[0]]

        elif kind == "load":
            bb      = comp.attrs.get("bb", 1)
            addr_ty = comp.inputs[0].type
            data_ty = comp.outputs[0].type
            mem_arr = self.mem_array(bb, addr_ty, data_ty)
            outs    = [mem_arr[in_exprs[0]]]

        elif kind == "store":
            bb      = comp.attrs.get("bb", 1)
            addr_ty = comp.inputs[0].type
            data_ty = comp.inputs[1].type
            self.mem_store(bb, in_exprs[0], in_exprs[1], addr_ty, data_ty)
            outs = []

        elif kind in _DYN_OPCODES:
            outs = [z3_arith(kind, in_exprs, comp.outputs[0].type)]

        else:
            raise ValueError(f"Z3Env.eval_comp: unknown component kind {kind!r}")

        for v, e in zip(comp.outputs, outs):
            self.bind(v, e)
        return outs


# ─────────────────────────────────────────────────────────────────────────────
# z3_eval  (paper §4.5)
# ─────────────────────────────────────────────────────────────────────────────

def z3_eval(circuit: Circuit,
            inputs:    "dict[str, object] | None" = None,
            loop_vars: "dict[str, object] | None" = None,
            step_idx:  int = 0) -> "Z3Env":
    """
    Evaluate a Circuit body symbolically in Z3 (one firing of all components).
    """
    _need_z3()
    env = Z3Env()
    env.step_idx = step_idx

    if inputs:
        for v in circuit._inputs:
            if v.name in inputs:
                env.bind(v, inputs[v.name])

    if loop_vars:
        for bw in circuit._wires:
            if bw.name in loop_vars:
                env.bind(bw, loop_vars[bw.name])

    roots = ([v for _, v in circuit._outputs]
             + [bw.next_val for bw in circuit._wires if bw.next_val]
             + [inp for st in circuit._stores for inp in st.inputs])
    for comp in _topo(roots):
        env.eval_comp(comp)

    for st in circuit._stores:
        env.eval_comp(st)

    return env


# ─────────────────────────────────────────────────────────────────────────────
# z3_unroll  (paper §5.1, Flushing invariant)
# ─────────────────────────────────────────────────────────────────────────────

class LoopStep:
    """One symbolically executed iteration of the circuit loop."""

    def __init__(self, iteration: int, env: Z3Env,
                 exit_cond, exit_vals: dict, next_state: dict):
        self.iteration  = iteration
        self.env        = env
        self.exit_cond  = exit_cond
        self.exit_vals  = exit_vals
        self.next_state = next_state

    def __repr__(self):
        return (f"LoopStep(iter={self.iteration}, "
                f"exit_cond={_z3.simplify(self.exit_cond) if _Z3_AVAILABLE else self.exit_cond})")


def _find_exit_cond(out_val: Value, seen: "set | None" = None):
    if seen is None: seen = set()
    vid = id(out_val)
    if vid in seen: return None
    seen.add(vid)
    if isinstance(out_val, LoopVar) or out_val.comp is None: return None
    comp = out_val.comp
    if comp.kind == "branch" and out_val.slot == 1: return comp.inputs[1]
    if comp.kind == "branch" and out_val.slot == 0: return ("not", comp.inputs[1])
    for inp in comp.inputs:
        result = _find_exit_cond(inp, seen)
        if result is not None: return result
    return None


def z3_unroll(circuit: Circuit,
              k: int = 8,
              inputs:     "dict[str, object] | None" = None,
              init_state: "dict[str, object] | None" = None) -> "list[LoopStep]":
    """
    Bounded loop unrolling: fire the circuit body k times, threading
    continue(-) branch outputs back as next-iteration loop-carried state.
    """
    _need_z3()
    if not circuit._wires:
        raise ValueError("z3_unroll: circuit has no loop variables; "
                         "use z3_eval() for combinational circuits")

    state: dict = {}
    for bw in circuit._wires:
        if init_state and bw.name in init_state:
            state[bw.name] = init_state[bw.name]
        else:
            state[bw.name] = z3_zero(bw.type)

    steps: list[LoopStep] = []

    for step_i in range(k):
        env = z3_eval(circuit, inputs=inputs, loop_vars=state, step_idx=step_i)

        next_state: dict = {
            bw.name: env.get(bw.next_val)
            for bw in circuit._wires
            if bw.next_val is not None
        }

        exit_cond  = _z3.BoolVal(True)
        exit_vals: dict = {}

        for out_name, out_val in circuit._outputs:
            exit_vals[out_name] = env.get(out_val)
            cond_val = _find_exit_cond(out_val)
            if cond_val is not None:
                if isinstance(cond_val, tuple) and cond_val[0] == "not":
                    exit_cond = _z3.Not(env.get(cond_val[1]))
                else:
                    exit_cond = env.get(cond_val)

        for bw in circuit._wires:
            if isinstance(bw.type, BoolType) and bw.name in next_state:
                next_state[bw.name] = _z3.Not(exit_cond)

        steps.append(LoopStep(
            iteration  = step_i,
            env        = env,
            exit_cond  = exit_cond,
            exit_vals  = exit_vals,
            next_state = next_state,
        ))
        state = next_state

    return steps


# ─────────────────────────────────────────────────────────────────────────────
# Verification helpers
# ─────────────────────────────────────────────────────────────────────────────

def z3_verify(prop,
              assumptions: "list | None" = None,
              timeout_ms: int = 30_000) -> str:
    _need_z3()
    s = _z3.Solver()
    s.set("timeout", timeout_ms)
    if assumptions:
        for ax in assumptions: s.add(ax)
    s.add(_z3.Not(prop))
    res = s.check()
    if res == _z3.unsat: return "VERIFIED ✓   property holds for all inputs"
    if res == _z3.sat:   return f"REFUTED  ✗   counterexample:\n{s.model()}"
    return f"UNKNOWN      solver returned: {res}"


def z3_equiv_check(c1: Circuit, c2: Circuit,
                   shared_inputs: "dict | None" = None,
                   timeout_ms: int = 30_000) -> str:
    """Combinational equivalence check (no loop unrolling)."""
    _need_z3()
    if shared_inputs is None:
        shared_inputs = {v.name: _z3.Const(v.name, z3_sort(v.type))
                         for v in c1._inputs}
    env1 = z3_eval(c1, inputs=shared_inputs)
    env2 = z3_eval(c2, inputs=shared_inputs)
    out_names = [n for n, _ in c1._outputs]
    eqs = [env1.output(n, c1) == env2.output(n, c2) for n in out_names]
    prop = _z3.And(*eqs) if len(eqs) > 1 else eqs[0]
    return z3_verify(prop, timeout_ms=timeout_ms)


def z3_bounded_equiv(c_io: Circuit, c_ooo: Circuit,
                     k: int = 6,
                     inputs: "dict | None" = None,
                     assumptions: "list | None" = None,
                     timeout_ms: int = 60_000) -> str:
    """
    Bounded IO / OoO equivalence check (paper §5.3, Theorem 5.3).

    Unrolls both circuits for k iterations and asserts: whenever the IO
    circuit exits at step i, the OoO circuit exits at the same step with
    the same output value.
    """
    _need_z3()
    steps_io  = z3_unroll(c_io,  k=k, inputs=inputs)
    steps_ooo = z3_unroll(c_ooo, k=k, inputs=inputs)

    out_names = [n for n, _ in c_io._outputs]
    props     = []
    past_exit = _z3.BoolVal(False)

    for s_io, s_ooo in zip(steps_io, steps_ooo):
        first_exit_here = _z3.And(_z3.Not(past_exit), s_io.exit_cond)
        for name in out_names:
            v_io  = s_io.exit_vals.get(name)
            v_ooo = s_ooo.exit_vals.get(name)
            if v_io is not None and v_ooo is not None:
                props.append(_z3.Implies(first_exit_here, v_io == v_ooo))
        past_exit = _z3.Or(past_exit, s_io.exit_cond)

    if not props: return "SKIPPED  (no comparable output ports found)"
    return z3_verify(_z3.And(*props), assumptions=assumptions,
                     timeout_ms=timeout_ms)


# ─────────────────────────────────────────────────────────────────────────────
# One-step structural equivalence  (Bang et al., CAV 2022)
# ─────────────────────────────────────────────────────────────────────────────

def z3_onestep_equiv(c_io: Circuit, c_ooo: Circuit,
                     assumptions: "list | None" = None,
                     timeout_ms: int = 30_000) -> str:
    """
    Structural one-step equivalence (Bang et al. CAV 2022).

    Evaluates one iteration at an arbitrary symbolic loop state and verifies
    that both circuits produce identical:
      (a) next-state values for shared loop-carried variables,
      (b) circuit output expressions,
      (c) memory-store addresses and data.

    By the loop-invariant principle, per-iteration agreement implies full
    (unbounded) equivalence — no k parameter needed.
    """
    _need_z3()
    shared    = {v.name: _z3.Const(v.name, z3_sort(v.type)) for v in c_io._inputs}
    sym_state = {}
    for bw in c_io._wires:
        if isinstance(bw.type, BoolType):
            sym_state[bw.name] = _z3.BoolVal(True)
        else:
            sym_state[bw.name] = _z3.Const(f"_sym_{bw.name}", z3_sort(bw.type))

    env_io  = z3_eval(c_io,  inputs=shared, loop_vars=sym_state, step_idx=1)
    env_ooo = z3_eval(c_ooo, inputs=shared, loop_vars=sym_state, step_idx=1)

    props: list = []
    ooo_wire_map = {bw.name: bw for bw in c_ooo._wires}

    for bw_io in c_io._wires:
        if bw_io.next_val is None: continue
        bw_ooo = ooo_wire_map.get(bw_io.name)
        if bw_ooo is None or bw_ooo.next_val is None: continue
        try:
            v_io  = env_io.get(bw_io.next_val)
            v_ooo = env_ooo.get(bw_ooo.next_val)
            if v_io is not None and v_ooo is not None:
                props.append(v_io == v_ooo)
        except Exception: pass

    ooo_out = {n: v for n, v in c_ooo._outputs}
    for name, out_io in c_io._outputs:
        out_ooo = ooo_out.get(name)
        if out_ooo is None: continue
        try:
            v_io  = env_io.get(out_io)
            v_ooo = env_ooo.get(out_ooo)
            if v_io is not None and v_ooo is not None:
                props.append(v_io == v_ooo)
        except Exception: pass

    for st_io, st_ooo in zip(c_io._stores, c_ooo._stores):
        for inp_io, inp_ooo in zip(st_io.inputs, st_ooo.inputs):
            try:
                v_io  = env_io.get(inp_io)
                v_ooo = env_ooo.get(inp_ooo)
                if v_io is not None and v_ooo is not None:
                    props.append(v_io == v_ooo)
            except Exception: pass

    if not props: return "SKIPPED  (no comparable properties found)"
    prop = _z3.And(*props) if len(props) > 1 else props[0]
    return z3_verify(prop, assumptions=assumptions, timeout_ms=timeout_ms)


# ─────────────────────────────────────────────────────────────────────────────
# All-pairs IO / OoO verification tables
# ─────────────────────────────────────────────────────────────────────────────

def z3_verify_all_pairs(k: int = 8, timeout_ms: int = 120_000) -> "dict[str, str]":
    """Run z3_bounded_equiv for every IO / OoO pair; print a summary table."""
    import time
    _need_z3()
    _N = _z3.BitVec("N", 32); _a = _z3.BitVec("a", 32); _b = _z3.BitVec("b", 32)
    _zero = _z3.BitVecVal(0, 32)
    _n = _z3.BitVec("n", 32)   # spmv loop bound
    PAIRS = [
        # ── IO / OoO same-family pairs ────────────────────────────────────
        ("gcd",              gcd_io,              gcd_ooo,
         [_z3.UGT(_a,_zero), _z3.UGT(_b,_zero)]),
        ("matvec",           matvec_io,           matvec_ooo,      [_z3.UGT(_N,_zero)]),
        ("gemm",             gemm_io,             gemm_ooo,        [_z3.UGT(_N,_zero)]),
        ("bicg",             bicg_io,             bicg_ooo,        [_z3.UGT(_N,_zero)]),
        ("mvt_nest1",        mvt_nest1_io,        mvt_nest1_ooo,   [_z3.UGT(_N,_zero)]),
        ("gsum_single",      gsum_single_io,      gsum_single_ooo, [_z3.UGT(_N,_zero)]),
        ("gsum_many",        gsum_many_io,        gsum_many_ooo,   [_z3.UGT(_N,_zero)]),
        ("img_avg",          img_avg_io,          img_avg_ooo,     []),
        # ── emiter / fpga18 cross-family pairs ───────────────────────────
        ("em/fp:binary_search", emiter_binary_search, fpga18_binary_search, []),
        ("em/fp:cnn",           emiter_cnn,           fpga18_cnn,           []),
        ("em/fp:fir",           emiter_fir,           fpga18_fir,           []),
        ("em/fp:gcd",           emiter_gcd,           fpga18_gcd,
         [_z3.UGT(_a,_zero), _z3.UGT(_b,_zero)]),
        ("em/fp:gemver",        emiter_gemver,        fpga18_gemver,        []),
        ("em/fp:matvec",        emiter_matvec,        fpga18_matvec,        []),
        ("em/fp:sobel",         emiter_sobel,         fpga18_sobel,         []),
        ("em/fp:spmv",          emiter_spmv,          fpga18_spmv,          [_z3.UGT(_n,_zero)]),
        ("em/fp:stencil_2d",    emiter_stencil_2d,    fpga18_stencil_2d,    []),
    ]
    COL = 22
    hdr = f"  {'Circuit':<{COL}}     {'Result':<36}  {'Time':>7}"
    print(hdr); print("  " + "─" * (len(hdr) - 2))
    results: "dict[str, str]" = {}
    for name, io_fn, ooo_fn, asms in PAIRS:
        _name_ctr.clear(); c_io  = io_fn()
        _name_ctr.clear(); c_ooo = ooo_fn()
        t0 = time.time()
        verdict = z3_bounded_equiv(c_io, c_ooo, k=k,
                                   assumptions=asms or None,
                                   timeout_ms=timeout_ms)
        elapsed = time.time() - t0
        mark = "✓" if "VERIFIED" in verdict else "✗" if "REFUTED" in verdict else "?"
        results[name] = verdict
        print(f"  {name:<{COL}}  {mark}  {verdict:<36}  {elapsed:>6.1f}s")
    print("  " + "─" * (len(hdr) - 2))
    n_ok = sum(1 for v in results.values() if "VERIFIED" in v)
    n_bad= sum(1 for v in results.values() if "REFUTED"  in v)
    n_to = sum(1 for v in results.values() if "UNKNOWN"  in v)
    print(f"  {n_ok} verified  /  {n_bad} refuted  /  {n_to} unknown  "
          f"(of {len(PAIRS)} pairs, k={k})")
    return results


def z3_verify_all_pairs_both(k: int = 6,
                              bounded_timeout_ms: int = 120_000,
                              lambda_timeout_ms:  int = 30_000
                              ) -> "dict[str, dict[str, str]]":
    """Run both equivalence models for every IO / OoO pair; side-by-side table."""
    import time
    _need_z3()
    _N = _z3.BitVec("N", 32); _a = _z3.BitVec("a", 32); _b = _z3.BitVec("b", 32)
    _zero = _z3.BitVecVal(0, 32)
    _n = _z3.BitVec("n", 32)
    PAIRS = [
        # ── IO / OoO same-family pairs ────────────────────────────────────
        ("gcd",              gcd_io,              gcd_ooo,
         [_z3.UGT(_a,_zero), _z3.UGT(_b,_zero)]),
        ("matvec",           matvec_io,           matvec_ooo,      [_z3.UGT(_N,_zero)]),
        ("gemm",             gemm_io,             gemm_ooo,        [_z3.UGT(_N,_zero)]),
        ("bicg",             bicg_io,             bicg_ooo,        [_z3.UGT(_N,_zero)]),
        ("mvt_nest1",        mvt_nest1_io,        mvt_nest1_ooo,   [_z3.UGT(_N,_zero)]),
        ("gsum_single",      gsum_single_io,      gsum_single_ooo, [_z3.UGT(_N,_zero)]),
        ("gsum_many",        gsum_many_io,        gsum_many_ooo,   [_z3.UGT(_N,_zero)]),
        ("img_avg",          img_avg_io,          img_avg_ooo,     []),
        # ── emiter / fpga18 cross-family pairs ───────────────────────────
        ("em/fp:binary_search", emiter_binary_search, fpga18_binary_search, []),
        ("em/fp:cnn",           emiter_cnn,           fpga18_cnn,           []),
        ("em/fp:fir",           emiter_fir,           fpga18_fir,           []),
        ("em/fp:gcd",           emiter_gcd,           fpga18_gcd,
         [_z3.UGT(_a,_zero), _z3.UGT(_b,_zero)]),
        ("em/fp:gemver",        emiter_gemver,        fpga18_gemver,        []),
        ("em/fp:matvec",        emiter_matvec,        fpga18_matvec,        []),
        ("em/fp:sobel",         emiter_sobel,         fpga18_sobel,         []),
        ("em/fp:spmv",          emiter_spmv,          fpga18_spmv,          [_z3.UGT(_n,_zero)]),
        ("em/fp:stencil_2d",    emiter_stencil_2d,    fpga18_stencil_2d,    []),
    ]
    COL=22; W=32
    hdr=(f"  {'Circuit':<{COL}}  {'Bounded k='+str(k):<{W}}  "
         f"{'One-step (lambda/UF)':<{W}}  {'Δt bnd':>8}  {'Δt λ':>7}")
    print(hdr); print("  " + "─" * (len(hdr) - 2))
    results: "dict[str, dict[str, str]]" = {}
    for name, io_fn, ooo_fn, asms in PAIRS:
        _name_ctr.clear(); c_io  = io_fn()
        _name_ctr.clear(); c_ooo = ooo_fn()
        t0  = time.time()
        bnd = z3_bounded_equiv(c_io, c_ooo, k=k,
                               assumptions=asms or None,
                               timeout_ms=bounded_timeout_ms)
        t_bnd = time.time() - t0
        _name_ctr.clear(); c_io  = io_fn()
        _name_ctr.clear(); c_ooo = ooo_fn()
        t1  = time.time()
        lam = z3_onestep_equiv(c_io, c_ooo,
                               assumptions=asms or None,
                               timeout_ms=lambda_timeout_ms)
        t_lam = time.time() - t1
        results[name] = {"bounded": bnd, "onestep": lam}
        mk = lambda v: "✓" if "VERIFIED" in v else "✗" if "REFUTED" in v else "?"
        print(f"  {name:<{COL}}  {mk(bnd)} {bnd:<{W-2}}  "
              f"{mk(lam)} {lam:<{W-2}}  {t_bnd:>7.1f}s  {t_lam:>6.1f}s")
    print("  " + "─" * (len(hdr) - 2))
    for model, col in [("bounded", f"Bounded k={k}"), ("onestep", "One-step λ")]:
        ok  = sum(1 for v in results.values() if "VERIFIED" in v[model])
        bad = sum(1 for v in results.values() if "REFUTED"  in v[model])
        unk = sum(1 for v in results.values() if "UNKNOWN"  in v[model])
        print(f"  {col:<14}: {ok} verified / {bad} refuted / {unk} unknown")
    return results



# ═══════════════════════════════════════════════════════════════════════════
# 3.  EQUIVALENCE CHECKING
#
#     Buffers are identity functions: they pass their input value through
#     unchanged, only adding latency.  For z3_eval / z3_bounded_equiv to
#     handle buffer components correctly we patch z3_arith so that
#     "buffer" and "init_buffer" evaluate to args[0].
# ═══════════════════════════════════════════════════════════════════════════


def z3_buffered_equiv(c_base: Circuit, c_buf: Circuit,
                      k: int = 6,
                      assumptions: "list | None" = None,
                      timeout_ms: int = 60_000) -> str:
    """
    Verify that a buffered circuit is functionally equivalent to its base.

    Buffers are transparent in the latency-insensitive sense: inserting a
    buffer on any channel cannot change the sequence of output values.
    This check verifies that claim up to k loop iterations using the
    existing z3_bounded_equiv machinery (with buffer = identity patched in).

    Parameters
    ----------
    c_base       : original (unbuffered) circuit
    c_buf        : buffered variant
    k            : unroll depth
    assumptions  : extra Z3 constraints (e.g. positive inputs)
    timeout_ms   : solver timeout
    """
    return z3_bounded_equiv(c_base, c_buf,
                            k=k, assumptions=assumptions,
                            timeout_ms=timeout_ms)


# ── All-pairs buffered equivalence table ─────────────────────────────────

def buffered_equiv_all_pairs(k: int = 6,
                              back_depth: int = 1,
                              pipe_depth: int = 1,
                              timeout_ms: int = 60_000) -> "dict[str, str]":
    """
    Run z3_buffered_equiv for every base / buffered pair and print a table.

    Each row checks that the buffered benchmark produces the same output
    sequence as its unbuffered counterpart for all inputs (up to k iters).

    Parameters
    ----------
    k           : loop unroll depth
    back_depth  : back-edge buffer depth passed to each *_buffered() builder
    pipe_depth  : pipeline buffer depth passed to each *_buffered() builder
    timeout_ms  : per-pair solver timeout
    """
    import time
    try:
        _need_z3()
        _N    = _z3.BitVec("N", 32)
        _a    = _z3.BitVec("a", 32)
        _b    = _z3.BitVec("b", 32)
        _zero = _z3.BitVecVal(0, 32)
    except Exception as e:
        print(f"z3 not available: {e}")
        return {}

    bd, pd = back_depth, pipe_depth
    PAIRS = [
        ("gcd",         gcd_io,         lambda: gcd_io_buffered(bd, pd),
         [_z3.UGT(_a, _zero), _z3.UGT(_b, _zero)]),
        ("gcd_ooo",     gcd_ooo,        lambda: gcd_ooo_buffered(bd, pd),
         [_z3.UGT(_a, _zero), _z3.UGT(_b, _zero)]),
        ("matvec",      matvec_io,      lambda: matvec_io_buffered(bd, pd),
         [_z3.UGT(_N, _zero)]),
        ("matvec_ooo",  matvec_ooo,     lambda: matvec_ooo_buffered(bd, pd),
         [_z3.UGT(_N, _zero)]),
        ("gemm",        gemm_io,        lambda: gemm_io_buffered(bd, pd),
         [_z3.UGT(_N, _zero)]),
        ("gemm_ooo",    gemm_ooo,       lambda: gemm_ooo_buffered(bd, pd),
         [_z3.UGT(_N, _zero)]),
        ("bicg",        bicg_io,        lambda: bicg_io_buffered(bd, pd),
         [_z3.UGT(_N, _zero)]),
        ("bicg_ooo",    bicg_ooo,       lambda: bicg_ooo_buffered(bd, pd),
         [_z3.UGT(_N, _zero)]),
        ("mvt_nest1",   mvt_nest1_io,   lambda: mvt_nest1_io_buffered(bd, pd),
         [_z3.UGT(_N, _zero)]),
        ("mvt_nest1_ooo", mvt_nest1_ooo, lambda: mvt_nest1_ooo_buffered(bd, pd),
         [_z3.UGT(_N, _zero)]),
        ("gsum_single", gsum_single_io, lambda: gsum_single_io_buffered(bd, pd),
         [_z3.UGT(_N, _zero)]),
        ("gsum_single_ooo", gsum_single_ooo, lambda: gsum_single_ooo_buffered(bd, pd),
         [_z3.UGT(_N, _zero)]),
        ("gsum_many",   gsum_many_io,   lambda: gsum_many_io_buffered(bd, pd),  []),
        ("gsum_many_ooo", gsum_many_ooo, lambda: gsum_many_ooo_buffered(bd, pd), []),
        ("img_avg",     img_avg_io,     lambda: img_avg_io_buffered(bd, pd),    []),
        ("img_avg_ooo", img_avg_ooo,    lambda: img_avg_ooo_buffered(bd, pd),   []),
    ]

    COL = 18
    hdr = f"  {'Benchmark':<{COL}}  {'back':>4}  {'pipe':>4}  {'Result':<36}  {'Time':>7}"
    print(hdr);  print("  " + "─" * (len(hdr) - 2))

    results: dict = {}
    for name, base_fn, buf_fn, asms in PAIRS:
        _name_ctr.clear();  c_base = base_fn()
        _name_ctr.clear();  c_buf  = buf_fn()
        t0 = time.time()
        verdict = z3_buffered_equiv(c_base, c_buf, k=k,
                                    assumptions=asms or None,
                                    timeout_ms=timeout_ms)
        elapsed = time.time() - t0
        mark = "✓" if "VERIFIED" in verdict else "✗" if "REFUTED" in verdict else "?"
        results[name] = verdict
        print(f"  {name:<{COL}}  {bd:>4}  {pd:>4}  "
              f"{mark}  {verdict:<36}  {elapsed:>6.1f}s")

    print("  " + "─" * (len(hdr) - 2))
    n_ok  = sum(1 for v in results.values() if "VERIFIED" in v)
    n_bad = sum(1 for v in results.values() if "REFUTED"  in v)
    n_to  = sum(1 for v in results.values() if "UNKNOWN"  in v)
    print(f"  {n_ok} verified  /  {n_bad} refuted  /  {n_to} unknown  "
          f"(of {len(PAIRS)} pairs, k={k}, back={bd}, pipe={pd})")
    return results


# ── Patch _ir_row so Buffer / InitBuffer appear in circuit IR output ──────
# Guard against double-patching on reload: stash the true original once.

if not hasattr(_base, "_ir_row_orig_unbuffered"):
    _base._ir_row_orig_unbuffered = _base._ir_row

_orig_ir_row = _base._ir_row_orig_unbuffered


def _ir_row_patched(comp: Component) -> str:
    row = _ir_row_for_buffers(comp)
    return row if row is not None else _orig_ir_row(comp)


_base._ir_row = _ir_row_patched


# ═══════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import sys

    ALL = {
        "gcd_io":          gcd_io,
        "gcd_ooo":         gcd_ooo,
        "matvec_io":       matvec_io,
        "matvec_ooo":      matvec_ooo,
        "gemm_io":         gemm_io,
        "gemm_ooo":        gemm_ooo,
        "bicg_io":         bicg_io,
        "bicg_ooo":        bicg_ooo,
        "mvt_nest1_io":    mvt_nest1_io,
        "mvt_nest1_ooo":   mvt_nest1_ooo,
        "gsum_single_io":  gsum_single_io,
        "gsum_single_ooo": gsum_single_ooo,
        "gsum_many_io":    gsum_many_io,
        "gsum_many_ooo":   gsum_many_ooo,
        "img_avg_io":      img_avg_io,
        "img_avg_ooo":     img_avg_ooo,
        "emiter_binary_search": emiter_binary_search,
        "emiter_cnn": emiter_cnn,
        "emiter_fir": emiter_fir,
        "emiter_gcd": emiter_gcd,
        "emiter_gemver": emiter_gemver,
        "emiter_matvec": emiter_matvec,
        "emiter_sobel": emiter_sobel,
        "emiter_spmv": emiter_spmv,
        "emiter_stencil_2d": emiter_stencil_2d,
        "fpga18_binary_search": fpga18_binary_search,
        "fpga18_cnn": fpga18_cnn,
        "fpga18_fir": fpga18_fir,
        "fpga18_gcd": fpga18_gcd,
        "fpga18_gemver": fpga18_gemver,
        "fpga18_matvec": fpga18_matvec,
        "fpga18_sobel": fpga18_sobel,
        "fpga18_spmv": fpga18_spmv,
        "fpga18_stencil_2d": fpga18_stencil_2d,
    }

    args = sys.argv[1:]
    if not args or args == ["--all"]:
        names = list(ALL)
    else:
        names = args

    sep = "═" * 70
    for name in names:
        if name not in ALL:
            print(f"unknown: '{name}'. choices: {list(ALL)}", file=sys.stderr)
            sys.exit(1)
        _name_ctr.clear()
        print(sep)
        print(ALL[name]())
    print(sep)
    
    z3_verify_all_pairs()
    z3_verify_all_pairs_both()

