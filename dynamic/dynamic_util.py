import sys

from . import constant


def build_dynamic_api_url(mid, offset=""):
    if offset:
        return f"{constant.DYNAMIC_API_ROOT}?host_mid={mid}&offset={offset}"
    return f"{constant.DYNAMIC_API_ROOT}?host_mid={mid}"


def has_more(resp):
    return resp["data"]["has_more"]


def build_next_dynamic_api_url(mid, resp):
    if not has_more(resp):
        return ""
    return build_dynamic_api_url(mid, resp["data"]["offset"])


def parse_metadata(resp):
    metadata = {}
    skipped_ids = set()

    for item in resp["data"]["items"]:
        if item["type"] != "DYNAMIC_TYPE_DRAW":
            continue

        id_str = item["id_str"]
        module_dynamic = item["modules"]["module_dynamic"]
        major = module_dynamic["major"]
        if major is None:
            print(f"Warning: dynamic {id_str} has no image details; will retry", file=sys.stderr)
            skipped_ids.add(id_str)
            continue

        pub_ts = item["modules"]["module_author"]["pub_ts"]
        draw = major["draw"]

        metadata[id_str] = {
            "t_url": "https://t.bilibili.com/" + id_str,
            "doc_id": draw["id"],
            "upload_timestamp": pub_ts,
            "pictures": [item["src"] for item in draw["items"]],
        }

    return metadata, skipped_ids


def parse_opus_description(resp):
    if resp.get("code") != 0:
        raise ValueError(
            f"Opus API error {resp.get('code')}: {resp.get('message')}")

    try:
        modules = resp["data"]["item"]["modules"]
        content_modules = [module["module_content"] for module in modules
                           if module["module_type"] == "MODULE_TYPE_CONTENT"]
        if len(content_modules) != 1 or content_modules[0] is None:
            raise ValueError(
                "Opus response does not contain one content module")

        paragraphs = []
        for paragraph in content_modules[0]["paragraphs"]:
            paragraph_type = paragraph["para_type"]
            if paragraph_type in (2, 6):
                continue
            if paragraph_type != 1:
                raise ValueError(
                    f"Unsupported opus paragraph type: {paragraph_type}")
            words = []
            for node in paragraph["text"]["nodes"]:
                if node["type"] != "TEXT_NODE_TYPE_WORD":
                    raise ValueError(
                        f"Unsupported opus text node type: {node['type']}")
                words.append(node["word"]["words"])
            paragraphs.append("".join(words))
        return "\n".join(paragraphs)
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Malformed opus detail response: {exc}") from exc
