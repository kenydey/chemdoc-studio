# -*- coding: utf-8 -*-
"""运输分类的统一输入/候选/结果模型。

这一层只描述“分类器认为可能是什么”，不负责 SDS 渲染；任何候选都保留
规则来源、依据和不确定性，供上层选择器和第 14 部分输出使用。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class TransportCandidate:
    """一个运输危险类别候选。"""

    hazard_class: str
    pg: str = ""
    un: str = ""
    psn: str = ""
    status: str = "provisional"
    basis: str = ""
    assumptions: List[str] = field(default_factory=list)
    rule_id: str = ""
    source: str = ""
    # 例如：闪点/沸点、ATE、试验类别等，便于审计。
    inputs: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TransportClassification:
    """一次运输候选生成的结果。"""

    class3: tuple = (None, None, None, False)  # (pg, flash_point, boiling_point, estimated)
    class8: tuple = (None, False)              # (pg, estimated)
    class61: tuple = (None, [])                # (pg, routes)
    physical: Optional[Dict[str, Any]] = None
    environmental: bool = False
    candidates: List[TransportCandidate] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "class3": list(self.class3),
            "class8": list(self.class8),
            "class61": [self.class61[0], list(self.class61[1])],
            "physical": self.physical,
            "environmental": self.environmental,
            "candidates": [c.to_dict() for c in self.candidates],
            "warnings": list(self.warnings),
        }


__all__ = ["TransportCandidate", "TransportClassification"]
