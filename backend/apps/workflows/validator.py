"""Validador estructural, de contratos y de grafo acíclico dirigido (DAG)."""

import re
from collections import deque
from typing import Any

from pydantic import ValidationError

from apps.workflows.node_schemas import NODE_CONFIG_MODELS, NodeType

_VALID_VAR_NAME_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


def validate_workflow_definition(definition: dict[str, Any]) -> dict[str, Any]:
    """Valida un grafo de workflow asegurando DAG válido y contratos de nodos.

    Retorna siempre un diccionario con:
    ``{ is_valid, errors, warnings, topological_order }``.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(definition, dict):
        return {
            "is_valid": False,
            "errors": ["La definición del workflow debe ser un objeto JSON."],
            "warnings": [],
            "topological_order": [],
        }

    nodes = definition.get("nodes")
    edges = definition.get("edges")
    variables = definition.get("variables", [])

    if not isinstance(nodes, list) or len(nodes) == 0:
        return {
            "is_valid": False,
            "errors": ["El workflow debe contener al menos un nodo."],
            "warnings": [],
            "topological_order": [],
        }

    if not isinstance(edges, list):
        errors.append("El campo 'edges' debe ser una lista.")
        edges = []

    if not isinstance(variables, list):
        errors.append("El campo 'variables' debe ser una lista.")
        variables = []

    # Validar variables declaradas
    seen_vars: set[str] = set()
    for var in variables:
        if not isinstance(var, dict) or not _VALID_VAR_NAME_RE.match(str(var.get("name", ""))):
            errors.append("Cada variable debe tener un 'name' alfanumérico válido.")
            continue
        var_name = str(var["name"])
        if var_name in seen_vars:
            errors.append(f"Variable duplicada: '{var_name}'.")
        seen_vars.add(var_name)

    # Validar nodos y sus configuraciones Pydantic
    node_map: dict[str, dict[str, Any]] = {}
    trigger_ids: list[str] = []
    end_ids: list[str] = []

    for idx, raw_node in enumerate(nodes):
        if not isinstance(raw_node, dict):
            errors.append(f"El nodo en posición {idx} debe ser un objeto.")
            continue

        node_id = str(raw_node.get("id", "")).strip()
        if not node_id:
            errors.append(f"El nodo en posición {idx} no tiene 'id'.")
            continue
        if node_id in node_map:
            errors.append(f"Identificador de nodo duplicado: '{node_id}'.")
            continue

        raw_type = str(raw_node.get("type", "")).strip()
        try:
            node_type = NodeType(raw_type)
        except ValueError:
            errors.append(f"Tipo de nodo no soportado en '{node_id}': '{raw_type}'.")
            continue

        config_data = raw_node.get("config", {})
        if not isinstance(config_data, dict):
            errors.append(f"La configuración del nodo '{node_id}' debe ser un objeto.")
        else:
            schema_cls = NODE_CONFIG_MODELS[node_type]
            try:
                schema_cls.model_validate(config_data)
            except ValidationError as exc:
                errors.append(f"Configuración inválida en '{node_id}': {exc.errors()[0]['msg']}")

        node_map[node_id] = {"id": node_id, "type": node_type}
        if node_type == NodeType.TRIGGER:
            trigger_ids.append(node_id)
        elif node_type == NodeType.END:
            end_ids.append(node_id)

    if not trigger_ids:
        errors.append("El workflow debe incluir al menos un nodo de tipo 'trigger'.")
    if not end_ids:
        errors.append("El workflow debe incluir al menos un nodo de tipo 'end'.")

    # Construir adyacencia y validar aristas
    adjacency: dict[str, list[str]] = {nid: [] for nid in node_map}
    indegree: dict[str, int] = dict.fromkeys(node_map, 0)
    seen_edges: set[tuple[str, str, str]] = set()

    for idx, raw_edge in enumerate(edges):
        if not isinstance(raw_edge, dict):
            errors.append(f"La conexión en posición {idx} debe ser un objeto.")
            continue

        source = str(raw_edge.get("source", "")).strip()
        target = str(raw_edge.get("target", "")).strip()
        label = str(raw_edge.get("label", "")).strip()

        if source not in node_map or target not in node_map:
            errors.append(f"Conexión '{source} -> {target}' referencia nodos inexistentes.")
            continue
        if source == target:
            errors.append(f"Auto-ciclo no permitido en el nodo '{source}'.")
            continue

        edge_key = (source, target, label)
        if edge_key in seen_edges:
            errors.append(f"Conexión duplicada '{source} -> {target}'.")
            continue
        seen_edges.add(edge_key)

        if node_map[target]["type"] == NodeType.TRIGGER:
            errors.append(f"El nodo Trigger '{target}' no puede recibir conexiones entrantes.")
        if node_map[source]["type"] == NodeType.END:
            errors.append(f"El nodo End '{source}' no puede tener conexiones salientes.")

        adjacency[source].append(target)
        indegree[target] += 1

    # Detección de ciclos mediante ordenamiento topológico (Algoritmo de Kahn)
    queue: deque[str] = deque(nid for nid, deg in indegree.items() if deg == 0)
    topological_order: list[str] = []

    while queue:
        current = queue.popleft()
        topological_order.append(current)
        for neighbor in adjacency[current]:
            indegree[neighbor] -= 1
            if indegree[neighbor] == 0:
                queue.append(neighbor)

    if len(topological_order) != len(node_map):
        errors.append("El grafo contiene un ciclo; solo se permiten grafos acíclicos (DAG).")

    # Verificar alcanzabilidad desde nodos Trigger
    if trigger_ids:
        reachable: set[str] = set()
        bfs = deque(trigger_ids)
        while bfs:
            current = bfs.popleft()
            if current in reachable:
                continue
            reachable.add(current)
            for neighbor in adjacency.get(current, []):
                if neighbor not in reachable:
                    bfs.append(neighbor)

        unreachable = [nid for nid in node_map if nid not in reachable]
        if unreachable:
            joined = ", ".join(sorted(unreachable))
            errors.append(f"Nodos desconectados no alcanzables desde Trigger: {joined}.")

    if len(node_map) == 2 and trigger_ids and end_ids:
        warnings.append("El flujo solo contiene Trigger y End; agrega nodos de acción.")

    return {
        "is_valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "topological_order": topological_order if len(errors) == 0 else [],
    }
