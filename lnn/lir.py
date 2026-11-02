"""Logical Intermediate Representation (LIR) for continuous logical embeddings.

Defines a recursive Pydantic schema to represent arbitrary propositional logic
and relational assertions.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class LIRNode(BaseModel):
    """A recursive node representing a logical sub-formula or relation."""

    kind: Literal["and", "or", "not", "implies", "equiv", "relation", "atom"]
    name: str | None = None  # Used for relation name or atomic predicate
    args: list[str] | None = None  # Arguments for relation or atom (e.g. ["X", "Y"])
    operands: list[LIRNode] | None = Field(default_factory=list)  # Logical sub-formulas

    @classmethod
    def atom(cls, name: str, args: list[str] | None = None) -> LIRNode:
        """Create an atomic proposition node, e.g., 'fly(X)'."""
        return cls(kind="atom", name=name, args=args or [])

    @classmethod
    def relation(cls, name: str, args: list[str]) -> LIRNode:
        """Create a relational proposition node, e.g., 'greater_than(height(X), height(Y))'."""
        return cls(kind="relation", name=name, args=args)

    @classmethod
    def negate(cls, operand: LIRNode) -> LIRNode:
        """Create a NOT logical node."""
        return cls(kind="not", operands=[operand])

    @classmethod
    def conjunct(cls, *operands: LIRNode) -> LIRNode:
        """Create an AND logical node."""
        return cls(kind="and", operands=list(operands))

    @classmethod
    def disjunct(cls, *operands: LIRNode) -> LIRNode:
        """Create an OR logical node."""
        return cls(kind="or", operands=list(operands))

    @classmethod
    def implies(cls, antecedent: LIRNode, consequent: LIRNode) -> LIRNode:
        """Create an IMPLIES logical node."""
        return cls(kind="implies", operands=[antecedent, consequent])

    @classmethod
    def equiv(cls, operand_a: LIRNode, operand_b: LIRNode) -> LIRNode:
        """Create an EQUIVALENCE (IFF) logical node."""
        return cls(kind="equiv", operands=[operand_a, operand_b])

    def serialize(self) -> str:
        """Return a clean string representation of the logical tree."""
        if self.kind == "atom":
            args_str = f"({', '.join(self.args)})" if self.args else ""
            return f"{self.name}{args_str}"
        elif self.kind == "relation":
            return f"{self.name}({', '.join(self.args or [])})"
        elif self.kind == "not":
            assert self.operands and len(self.operands) == 1
            return f"¬({self.operands[0].serialize()})"
        elif self.kind == "and":
            assert self.operands
            return " ∧ ".join(f"({op.serialize()})" for op in self.operands)
        elif self.kind == "or":
            assert self.operands
            return " ∨ ".join(f"({op.serialize()})" for op in self.operands)
        elif self.kind == "implies":
            assert self.operands and len(self.operands) == 2
            return f"({self.operands[0].serialize()}) → ({self.operands[1].serialize()})"
        elif self.kind == "equiv":
            assert self.operands and len(self.operands) == 2
            return f"({self.operands[0].serialize()}) ↔ ({self.operands[1].serialize()})"
        return "?"
