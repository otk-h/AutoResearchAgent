from typing import Any

from core.agents.agent_factory import AgentFactory
from core.agents.base_agent import AgentConfig
from core.llm.adapter_base import ILLMProvider
from core.workflow.workflow_graph import WorkflowGraph
from core.workflow.node import LeafNode, CompositeNode
from utils.logger import setup_logger

logger = setup_logger(__name__)


class WorkflowSerializer:

    @staticmethod
    def deserialize(workflow_dict: dict, llm_provider: ILLMProvider) -> WorkflowGraph:
        graph = WorkflowGraph()
        nodes_raw = workflow_dict.get("nodes", [])
        edges_raw = workflow_dict.get("edges", [])

        if not nodes_raw:
            logger.warning("deserialize: workflow_dict has no nodes")
            return graph

        for node_entry in nodes_raw:
            node_id = node_entry.get("id")
            if not node_id:
                raise ValueError(f"Node entry missing 'id': {node_entry}")
            node_type = node_entry.get("type", "")
            if not node_type:
                raise ValueError(f"Node '{node_id}' missing 'type'")
            config_raw = node_entry.get("config", {})

            if node_type == "composite":
                sub_raw = config_raw.get("sub_workflow", {})
                if not sub_raw:
                    raise ValueError(f"Composite node '{node_id}' missing 'sub_workflow'")
                sub_graph = WorkflowSerializer.deserialize(sub_raw, llm_provider)
                composite = CompositeNode(node_id, name=config_raw.get("name", "SubWorkflow"))
                composite.set_workflow(sub_graph)
                graph.add_node(composite)
                graph.composites[node_id] = sub_graph
            else:
                config = WorkflowSerializer._build_config(node_type, config_raw)
                agent = AgentFactory.create_agent(node_type, config, llm_provider)
                leaf = LeafNode(node_id, agent)
                graph.add_node(leaf)

        for edge_entry in edges_raw:
            src = edge_entry.get("source_id")
            tgt = edge_entry.get("target_id")
            if src and tgt:
                condition = edge_entry.get("condition", "")
                graph.add_edge(src, tgt, condition)

        try:
            graph.validate()
        except ValueError as e:
            logger.warning("Graph validation: %s", e)

        logger.info("Deserialized: %d nodes, %d edges", len(graph), sum(1 for _ in graph.edges))
        return graph

    @staticmethod
    def serialize(graph: WorkflowGraph) -> dict:
        nodes_list: list[dict] = []
        for nid, node in graph.nodes:
            entry: dict[str, Any] = {"id": nid}
            if isinstance(node, LeafNode):
                entry["type"] = node.agent.config.name.lower()
                entry["config"] = node.agent.config.model_dump()
            elif isinstance(node, CompositeNode):
                entry["type"] = "composite"
                entry["config"] = {"name": node.name}
                if nid in graph.composites:
                    entry["config"]["sub_workflow"] = WorkflowSerializer.serialize(
                        graph.composites[nid])
            nodes_list.append(entry)

        edges_list = []
        for s, t in graph.edges:
            edge_entry = {"source_id": s, "target_id": t}
            cond = graph.get_edge_condition(s, t)
            if cond:
                edge_entry["condition"] = cond
            edges_list.append(edge_entry)
        return {"nodes": nodes_list, "edges": edges_list}

    @staticmethod
    def _build_config(agent_type: str, raw: dict) -> AgentConfig:
        return AgentConfig(
            name=raw.get("name", agent_type.capitalize()),
            description=raw.get("description", ""),
            system_prompt=raw.get("system_prompt", "You are a helpful AI assistant."),
            model=raw.get("model", ""),
            temperature=raw.get("temperature", 0.7),
            max_tokens=raw.get("max_tokens", 2048),
            skill_config=raw.get("skill_config", {}),
            retry_count=raw.get("retry_count", 3),
        )
