import logging

from open_webui.models.knowledge import KnowledgeForm, Knowledges
from open_webui.models.models import ModelForm, Models
from open_webui.models.prompts import PromptForm, Prompts
from open_webui.models.skills import SkillForm, Skills
from open_webui.models.users import Users

MANAGER = "home-lab-iac"
PROMPTS = [
    PromptForm(
        command="change-plan", name="Plan a homelab change",
        content="Plan this change: {{change}}. List dependencies, checks before rollout, "
        "steps, success criteria and rollback. Flag any risk to stored data.",
        meta={"managed_by": MANAGER}, access_grants=[],
    ),
    PromptForm(
        command="extract-decisions", name="Extract decisions and actions",
        content="From the attached documents, list decisions, owners, deadlines and open questions. "
        "Cite the source for each and mark missing details as unknown.",
        meta={"managed_by": MANAGER}, access_grants=[],
    ),
]
TRIAGE = SkillForm(
    id="homelab-triage", name="Homelab triage",
    description="Trace a failing homelab service from ingress to its dependencies.",
    content="Start with the exact error and last known good state. Trace DNS, TLS, ingress, "
    "service endpoints, workload readiness and storage in order. For each suspect hop, "
    "suggest a read-only check and explain what result would rule it out. "
    "Separate observations from hypotheses and avoid exposing credentials.",
    meta={"tags": [MANAGER]}, access_grants=[],
)
COLLECTION_MARKER = f"[{MANAGER}:homelab]"
KNOWLEDGE = KnowledgeForm(
    name="Homelab", description=f"Runbooks and infrastructure references. {COLLECTION_MARKER}",
    access_grants=[],
)


def managed(item, owner, marked):
    if item.user_id == owner and marked and not item.access_grants:
        return True
    logging.warning("Skipping conflicting workspace resource %s", item.id)
    return False


def saved(item):
    if item is None:
        raise RuntimeError("Open WebUI workspace write failed")
    return item


async def collection(owner):
    matches = [
        kb for kb in await Knowledges.get_knowledge_bases()
        if kb.name == KNOWLEDGE.name or COLLECTION_MARKER in kb.description
    ]
    if not matches:
        return saved(await Knowledges.insert_new_knowledge(owner, KNOWLEDGE))
    if len(matches) > 1:
        logging.warning("Ambiguous Homelab knowledge collection")
        return None
    kb = matches[0]
    if not managed(kb, owner, COLLECTION_MARKER in kb.description):
        return None
    if (kb.name, kb.description) != (KNOWLEDGE.name, KNOWLEDGE.description):
        return saved(await Knowledges.update_knowledge_by_id(kb.id, KNOWLEDGE))
    return kb


async def triage_skill(owner):
    skill = await Skills.get_skill_by_id(TRIAGE.id)
    named = await Skills.get_skill_by_name(TRIAGE.name)
    if named and named.id != TRIAGE.id:
        logging.warning("Conflicting Homelab triage skill name")
        return None
    if not skill:
        return saved(await Skills.insert_new_skill(owner, TRIAGE))
    if not managed(skill, owner, MANAGER in (skill.meta.tags or [])):
        return None
    fields = TRIAGE.model_dump(include={"name", "description", "content"})
    if skill.model_dump(include=set(fields)) != fields:
        return saved(await Skills.update_skill_by_id(
            skill.id, {**fields, "expected_version_id": skill.version_id}, user_id=owner,
        ))
    return skill


async def assistant(owner, id, name, base, system, **meta):
    form = ModelForm(
        id=id, name=name, base_model_id=base, params={"system": system},
        meta={"managed_by": MANAGER, **meta}, access_grants=[],
    )
    model = await Models.get_model_by_id(id)
    if not model:
        saved(await Models.insert_new_model(form, owner))
    elif managed(model, owner, getattr(model.meta, "managed_by", None) == MANAGER):
        fields = {"name", "base_model_id", "params", "meta"}
        if model.model_dump(include=fields) != form.model_dump(include=fields):
            saved(await Models.update_model_by_id(id, form, user_id=owner))


async def provision():
    admins = await Users.get_users(filter={"roles": ["admin"], "archived": False})
    if admins["total"] != 1:
        logging.warning("Workspace provisioning requires exactly one active admin")
        return
    owner = admins["users"][0].id
    for form in PROMPTS:
        prompt = await Prompts.get_prompt_by_command(form.command)
        if not prompt:
            saved(await Prompts.insert_new_prompt(owner, form))
        elif managed(prompt, owner, (prompt.meta or {}).get("managed_by") == MANAGER):
            if (prompt.name, prompt.content) != (form.name, form.content):
                saved(await Prompts.update_prompt_by_id(prompt.id, form, owner))

    await assistant(
        owner, "document-analyst", "Document Analyst", "local/document-analysis",
        "Answer from supplied documents. Cite pages or sections, highlight conflicting evidence "
        "and distinguish quotations from inference. Ask for the source if it is missing.",
    )
    kb = await collection(owner)
    skill = await triage_skill(owner)
    if kb and skill:
        await assistant(
            owner, "homelab", "Homelab", "local/analysis",
            "Help maintain the homelab using supplied runbooks and diagnostics. Start with "
            "read-only checks, prefer GitOps changes and include verification and rollback.",
            knowledge=[{"type": "collection", "id": kb.id, "name": kb.name}],
            skillIds=[skill.id],
        )
