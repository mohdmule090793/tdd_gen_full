# ─────────────────────────────────────────────────────────────────────────────
#  parser/models.py  —  Data classes for parsed Boomi process data
# ─────────────────────────────────────────────────────────────────────────────
from dataclasses import dataclass, field
from typing import List, Dict, Optional


@dataclass
class ConnectorInfo:
    shape_name:     str
    connector_type: str          # http, salesforce, wss, etc.
    action_type:    str          # Listen, Send, Get
    connection_id:  Optional[str] = None
    operation_id:   Optional[str] = None
    label:          str = ""


@dataclass
class ShapeInfo:
    name:       str
    shape_type: str              # start, map, decision, businessrules, etc.
    label:      str = ""
    connector:  Optional[ConnectorInfo] = None
    to_shapes:  List[Dict] = field(default_factory=list)   # [{toShape, identifier}]
    config:     Dict       = field(default_factory=dict)
    x:          float      = 0.0    # Boomi canvas x-coordinate
    y:          float      = 0.0    # Boomi canvas y-coordinate


@dataclass
class DDPInfo:
    shape_name:    str
    property_name: str
    property_id:   str
    value_type:    str           # static, track, profile, definedparameter
    value:         str = ""
    scope:         str = "document"  # document or process


@dataclass
class BusinessRuleInfo:
    profile_name: str
    fields:       List[str] = field(default_factory=list)
    conditions:   List[str] = field(default_factory=list)


@dataclass
class ErrorPathInfo:
    shape_name:   str
    catch_all:    bool
    retry_count:  int
    branch:       str = ""
    success_path: str = ""
    error_path:   str = ""


@dataclass
class ProcessData:
    component_id:   str
    name:           str
    version:        str
    folder_path:    str
    created_by:     str
    created_date:   str
    modified_date:  str
    settings:       Dict             = field(default_factory=dict)
    shapes:         List[ShapeInfo]  = field(default_factory=list)
    connectors:     List[ConnectorInfo] = field(default_factory=list)
    ddps:           List[DDPInfo]    = field(default_factory=list)
    business_rules: List[BusinessRuleInfo] = field(default_factory=list)
    error_paths:    List[ErrorPathInfo]    = field(default_factory=list)
    sub_process_ids: List[str]       = field(default_factory=list)
    message_payloads: List[str]      = field(default_factory=list)
    maps:           List[Dict]       = field(default_factory=list)
    is_main:        bool             = True
    parent_id:      Optional[str]    = None


@dataclass
class ProcessRouteEntry:
    key:         str
    key_label:   str
    process_id:  str


@dataclass
class ProcessRouteInfo:
    component_id: str
    name:         str
    entries:      List[ProcessRouteEntry] = field(default_factory=list)
    return_paths: List[Dict] = field(default_factory=list)  # [{id, label}]


@dataclass
class ProcessHierarchy:
    main_process:    Optional[ProcessData]       = None
    sub_processes:   List[ProcessData]           = field(default_factory=list)
    missing_sub_ids: List[str]                   = field(default_factory=list)
    all_processes:   List[ProcessData]           = field(default_factory=list)
    process_routes:  List[ProcessRouteInfo]      = field(default_factory=list)
    known_sub_names: Dict[str, str]              = field(default_factory=dict)
