# ─────────────────────────────────────────────────────────────────────────────
#  parser/xml_parser.py  —  Parses Boomi XML files into ProcessData objects
# ─────────────────────────────────────────────────────────────────────────────
import xml.etree.ElementTree as ET
from typing import List, Dict, Optional
from parser.models import (
    ProcessData, ShapeInfo, ConnectorInfo, DDPInfo,
    BusinessRuleInfo, ErrorPathInfo, ProcessRouteInfo, ProcessRouteEntry
)


NS = {"bns": "http://api.platform.boomi.com/"}


class BoomiXMLParser:

    def parse_file(self, xml_path: str) -> ProcessData:
        """Parse a single Boomi XML file into a ProcessData object."""
        with open(xml_path, "r", encoding="utf-8") as f:
            content = f.read()
        # Fix Boomi non-breaking space encoding issue
        content = content.replace('\xa0', ' ')
        return self.parse_string(content)

    def parse_string(self, xml_content: str) -> ProcessData:
        # Fix Boomi non-breaking space encoding issue
        xml_content = xml_content.replace('\xa0', ' ')
        root = ET.fromstring(xml_content)
        proc_elem = root.find(".//process")

        pd = ProcessData(
            component_id  = root.get("componentId", ""),
            name          = root.get("name", ""),
            version       = root.get("version", ""),
            folder_path   = root.get("folderFullPath", ""),
            created_by    = root.get("createdBy", ""),
            created_date  = root.get("createdDate", ""),
            modified_date = root.get("modifiedDate", ""),
        )

        if proc_elem is not None:
            pd.settings = self._parse_settings(proc_elem)
            shapes = proc_elem.findall(".//shape")
            for s in shapes:
                shape_info = self._parse_shape(s)
                pd.shapes.append(shape_info)
                if shape_info.connector:
                    pd.connectors.append(shape_info.connector)
                if shape_info.shape_type == "processcall":
                    sub_id = shape_info.config.get("sub_process_id")
                    if sub_id:
                        pd.sub_process_ids.append(sub_id)

            pd.ddps           = self._extract_ddps(shapes)
            pd.business_rules = self._extract_business_rules(shapes)
            pd.error_paths    = self._extract_error_paths(shapes)
            pd.message_payloads = self._extract_messages(shapes)
            pd.maps           = self._extract_maps(shapes)

        return pd

    def parse_multiple(self, xml_paths: List[str]) -> List[ProcessData]:
        results = []
        for path in xml_paths:
            try:
                pd = self.parse_file(path)
                print(f"  ✓ Parsed: {pd.name} (ID: {pd.component_id})")
                results.append(pd)
            except Exception as e:
                print(f"  ✗ Failed to parse {path}: {e}")
        return results

    def parse_process_routes(self, xml_paths: List[str]) -> List[ProcessRouteInfo]:
        """Parse process route XML files."""
        routes = []
        for path in xml_paths:
            try:
                route = self._parse_route_file(path)
                if route:
                    print(f"  ✓ Parsed route: {route.name} (ID: {route.component_id})")
                    routes.append(route)
            except Exception as e:
                print(f"  ✗ Failed to parse route {path}: {e}")
        return routes

    def _parse_route_file(self, xml_path: str) -> Optional[ProcessRouteInfo]:
        """Parse a single process route XML file."""
        with open(xml_path, "r", encoding="utf-8") as f:
            content = f.read()

        # Fix Boomi non-breaking space encoding issue
        content = content.replace('\xa0', ' ')

        root = ET.fromstring(content)

        # Only parse if type="processroute"
        if root.get("type") != "processroute":
            return None

        route = ProcessRouteInfo(
            component_id=root.get("componentId", ""),
            name=root.get("name", ""),
        )

        proc_route = root.find(".//ProcessRoute")
        if proc_route is not None:
            # Return paths
            for rp in proc_route.findall("returnPath"):
                route.return_paths.append({
                    "id": rp.get("id", ""),
                    "label": rp.get("label", ""),
                })

            # Process entries
            for pe in proc_route.findall("processEntry"):
                entry = ProcessRouteEntry(
                    key=pe.get("key", ""),
                    key_label=pe.get("keyLabel", ""),
                    process_id=pe.get("processId", ""),
                )
                route.entries.append(entry)

        return route

    # ── Private helpers ───────────────────────────────────────────────────────

    def _parse_settings(self, proc_elem) -> Dict:
        return {
            "allowSimultaneous":          proc_elem.get("allowSimultaneous", "false"),
            "enableUserLog":              proc_elem.get("enableUserLog", "false"),
            "processLogOnErrorOnly":      proc_elem.get("processLogOnErrorOnly", "false"),
            "purgeDataImmediately":       proc_elem.get("purgeDataImmediately", "false"),
            "stopProcessingIfZeroDocuments": proc_elem.get("stopProcessingIfZeroDocuments", "false"),
            "updateRunDates":             proc_elem.get("updateRunDates", "false"),
            "workload":                   proc_elem.get("workload", "general"),
        }

    def _parse_shape(self, shape_elem) -> ShapeInfo:
        name       = shape_elem.get("name", "")
        shape_type = shape_elem.get("shapetype", "")
        label      = shape_elem.get("userlabel", "")
        x          = float(shape_elem.get("x", "0"))
        y          = float(shape_elem.get("y", "0"))

        # Drag points (flow connections)
        to_shapes = []
        for dp in shape_elem.findall("dragpoints/dragpoint"):
            to_shapes.append({
                "toShape":    dp.get("toShape", ""),
                "identifier": dp.get("identifier", "") or dp.get("text", ""),
            })

        si = ShapeInfo(name=name, shape_type=shape_type, label=label, to_shapes=to_shapes, x=x, y=y)

        # Connector action
        ca = shape_elem.find("configuration/connectoraction")
        if ca is not None:
            si.connector = ConnectorInfo(
                shape_name     = name,
                connector_type = ca.get("connectorType", ""),
                action_type    = ca.get("actionType", ""),
                connection_id  = ca.get("connectionId"),
                operation_id   = ca.get("operationId"),
                label          = label,
            )

        # Process call
        pc = shape_elem.find("configuration/processcall")
        if pc is not None:
            si.config["sub_process_id"]   = pc.get("processId", "")
            si.config["sub_process_name"] = pc.get("processName", "")

        # Business rules
        br = shape_elem.find("configuration/businessrules")
        if br is not None:
            si.config["profile_name"] = br.get("profileName", "")
            si.config["profile_type"] = br.get("profileType", "")

        # Decision
        dec = shape_elem.find("configuration/decision")
        if dec is not None:
            si.config["decision"] = True

        # Catch errors
        ce = shape_elem.find("configuration/catcherrors")
        if ce is not None:
            si.config["catch_all"]   = ce.get("catchAll", "false")
            si.config["retry_count"] = ce.get("retryCount", "0")

        # Map
        mp = shape_elem.find("configuration/map")
        if mp is not None:
            si.config["map_id"] = mp.get("mapId", "")

        # Process route
        pr = shape_elem.find("configuration/processroutecall")
        if pr is not None:
            raw_id = pr.get("processRouteId", "")
            # Strip "resource::rout:" prefix
            si.config["process_route_id"] = raw_id.replace("resource::rout:", "")
            si.config["process_route_name"] = pr.get("processRouteName", "")

        return si

    def _extract_ddps(self, shapes) -> List[DDPInfo]:
        ddps = []
        for s in shapes:
            if s.get("shapetype") != "documentproperties":
                continue
            shape_name = s.get("name", "")
            for dp in s.findall("configuration/documentproperties/documentproperty"):
                pname = dp.get("name", "")
                pid   = dp.get("propertyId", "")
                scope = "process" if "process." in pid else "document"
                sv    = dp.find("sourcevalues/parametervalue")
                vtype = ""
                value = ""
                if sv is not None:
                    vtype = sv.get("valueType", "")
                    static = sv.find("staticparameter")
                    if static is not None:
                        value = static.get("staticproperty", "")
                    track = sv.find("trackparameter")
                    if track is not None:
                        value = track.get("propertyName", "")
                    defp = sv.find("definedprocessparameter")
                    if defp is not None:
                        value = defp.get("propertyLabel", "")
                ddps.append(DDPInfo(
                    shape_name=shape_name, property_name=pname,
                    property_id=pid, value_type=vtype, value=value, scope=scope
                ))
        return ddps

    def _extract_business_rules(self, shapes) -> List[BusinessRuleInfo]:
        rules = []
        for s in shapes:
            if s.get("shapetype") != "businessrules":
                continue
            br = s.find("configuration/businessrules")
            if br is None:
                continue
            profile = br.get("profileName", "")
            fields, conditions = [], []
            for rule in br.findall("rule"):
                for inp in rule.findall("input"):
                    fields.append(inp.get("alias", ""))
                cond = rule.find("condition")
                if cond is not None:
                    conditions.append(cond.get("operator", "and"))
            rules.append(BusinessRuleInfo(profile_name=profile, fields=fields, conditions=conditions))
        return rules

    def _extract_error_paths(self, shapes) -> List[ErrorPathInfo]:
        paths = []
        shape_map = {s.get("name"): (s.get("shapetype",""), s.get("userlabel","")) for s in shapes}
        for s in shapes:
            if s.get("shapetype") != "catcherrors":
                continue
            ce = s.find("configuration/catcherrors")
            if ce is None:
                continue
            success_path, error_path = "", ""
            for dp in s.findall("dragpoints/dragpoint"):
                ident   = dp.get("identifier", "")
                toShape = dp.get("toShape", "")
                ttype, tlabel = shape_map.get(toShape, ("?", "?"))
                desc = f"{toShape} ({ttype}: {tlabel})" if tlabel else f"{toShape} ({ttype})"
                if ident == "error":
                    error_path = desc
                else:
                    success_path = desc
            paths.append(ErrorPathInfo(
                shape_name   = s.get("name", ""),
                catch_all    = ce.get("catchAll", "false") == "true",
                retry_count  = int(ce.get("retryCount", "0")),
                success_path = success_path,
                error_path   = error_path,
            ))
        return paths

    def _extract_messages(self, shapes) -> List[str]:
        msgs = []
        for s in shapes:
            if s.get("shapetype") == "message":
                msg = s.find("configuration/message/msgTxt")
                if msg is not None and msg.text:
                    msgs.append(msg.text.strip()[:300])
        return msgs

    def _extract_maps(self, shapes) -> List[Dict]:
        maps = []
        for s in shapes:
            if s.get("shapetype") == "map":
                mp = s.find("configuration/map")
                if mp is not None:
                    maps.append({
                        "shape_name": s.get("name", ""),
                        "map_id":     mp.get("mapId", ""),
                        "label":      s.get("userlabel", ""),
                    })
        return maps
