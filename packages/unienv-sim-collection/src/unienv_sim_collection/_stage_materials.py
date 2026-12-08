"""Visual finish provenance and native MJCF authoring for the local stagers."""
from xml.etree import ElementTree as ET


def finish(metallic, roughness, rationale):
    return {"metallic": metallic, "roughness": roughness, "rationale": rationale}


def attribution(materials, base_color_source):
    return {"material_factors_author": "UniEnv, original visual estimates of the physical finishes",
            "base_color_source": base_color_source, "materials": materials}


def mjcf_materials(doc, folder, finishes):
    """Move the named definitions to our included layer without losing source attributes or textures."""
    layer = ET.Element("mujocoinclude")
    for asset in doc.findall("asset"):
        for material in asset.findall("material"):
            if row := finishes.get(material.get("name")):
                for key in ("metallic", "roughness"):
                    if key not in material.attrib:
                        material.set(key, str(row[key]))
                asset.remove(material)
                layer.append(material)
        if len(layer):
            ET.SubElement(asset, "include", file="pbr-materials.xml")
            break
    if {material.get("name") for material in layer} != finishes.keys():
        raise ValueError("PBR finish names do not match the staged MJCF material definitions")
    ET.indent(layer, space="  ")
    (folder / "pbr-materials.xml").write_bytes(ET.tostring(layer, encoding="utf-8") + b"\n")


def pinned_files(name, url, rev, path, files):
    """Mark upstream originals materialized for local use, not owned by the release archive."""
    return {"name": name, "url": url, "rev": rev, "path": path, "mount": ".",
            "include": sorted(files), "files": files}
