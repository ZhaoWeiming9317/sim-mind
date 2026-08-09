# Simulated Cognition

This context defines how the project distinguishes claimed cognitive machinery from cognition that demonstrably changes a result.

## Language

**Effective Capability**:
A cognitive mechanism whose removal or suppression causes an explainable change in candidates, ranking, or conclusion under a controlled comparison.
_Avoid_: Implemented capability, supported branch

**Cognitive Effect**:
An observed change one cognitive mechanism causes in another mechanism or in a later result. Mere data transfer or execution order is not an effect.
_Avoid_: Call edge, feedforward edge

**Cognitive Effect Log**:
The auditable record of Cognitive Effects that actually occurred during a reasoning episode.
_Avoid_: Cognitive topology, call graph

**Memory Constellation**:
A persistent graph of memories and concepts whose relationships can introduce a non-obvious memory into active reasoning.
_Avoid_: Trace graph, execution graph

**Topological Collision**:
A confrontation in active reasoning between viewpoints reached through different Memory Constellation paths, capable of producing a candidate not reducible to either starting viewpoint.
_Avoid_: Collision edge, co-occurrence

**Contradiction Relation**:
A Memory Constellation relationship that marks two viewpoints as incompatible. When one side matches an active candidate or remembered belief, the other is mandatory collision material.
_Avoid_: Negative similarity, weak disagreement

**Collision Dream**:
A previously rejected viewpoint retained because a later context may make it valuable enough to re-enter active consideration. It must be explicitly accepted or rejected when reactivated.
_Avoid_: Ordinary memory, retry

**Dream Association**:
A non-obvious Memory Constellation relationship discovered during offline consolidation. It is an inspiration seed and does not force a collision until a role turns it into a viewpoint.
_Avoid_: Contradiction, collision trigger

**Related Memory**:
A directly associated memory supplied as context without any obligation to activate or oppose it.
_Avoid_: Collision material

**Diversity Probe**:
A volatile cross-domain stimulus used to challenge a fragmented search space. It enters a collision only after becoming a concrete viewpoint.
_Avoid_: Persistent edge, mandatory challenge

**Topology-Derived Viewpoint**:
A candidate or challenge formed for the current question from a Memory Constellation path, retaining references to the seed, relationship, and remote memory that produced it.
_Avoid_: Raw memory node, unreferenced inspiration

**Effective Topological Collision**:
A Topological Collision in which the opposing role responds to a topology-derived viewpoint and the response changes the active battlefield or conclusion. Visibility without an effect is not an effective collision.
_Avoid_: Topology injection, collision job

**Memory Consolidation Cycle**:
An offline cycle that converts accepted reasoning episodes into Memory Constellation nodes and relationships before a later reasoning episode can use them.
_Avoid_: Online tick, automatic memory write
