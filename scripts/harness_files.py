"""集中定义可复制的工程文件，避免把产品资料和初始化能力带入下游。"""

from pathlib import Path
import stat
from site_profile import SITE_TEMPLATES


SKILLS = (
    "website-initialize", "website-define", "website-content", "website-design",
    "website-implement", "website-seo", "website-connect", "website-verify",
    "website-launch", "website-maintain", "website-update-content",
    "website-navigation", "website-content-list", "website-download", "website-contact",
)

DOC_NAMES = (
    "AGENT_POLICY", "ENGINEERING_RULES", "HARNESS_ENGINEERING", "MEMORY",
    "RULES_INDEX", "SITE_VERSION", "VISUAL_DECISIONS", "COMPONENT_CHECKS",
    "COMPONENT_LIBRARY", "COMPONENT_ADAPTERS", "PAGE_BLUEPRINTS", "VISUAL_BRIEF", "DEMO_CONTENT", "CONTENT_RULES", "DESIGN_STANDARDS", "TECHNICAL_BASELINE", "SEO",
    "CONVERSION", "ANALYTICS", "VERIFICATION", "RELEASE", "SOURCES", "WEBSITE_SETUP", "I18N", "SITE_TYPES",
    "WORKFLOW", "CONTENT_TEMPLATES", "PAGE_CATALOG", "MODULE_CATALOG", "STAGE_AUDIT", "MAINTENANCE",
    "BUILD_ARTIFACTS", "LOCAL_ACCEPTANCE", "COPYWRITING_PATTERNS", "RESPONSIVE_RECIPES", "LAYOUT_PATTERNS",
)

COMPONENT_FILES = (
    "assets/components/pricing.js",
    "templates/components/hugo/faq.html",
    "templates/components/plain/faq.html",
    "examples/components/states.html",
    "examples/components/en-states.html",
    "examples/components/release-1-0-0.html",
    "examples/components/release-0-9-0.html",
    "examples/components/release-0-8-0.html",
    "examples/components/en-release-1-0-0.html",
    "examples/components/en-release-0-9-0.html",
    "examples/components/en-release-0-8-0.html",

    'scripts/component_markup.py',
    'assets/components/collection-state.js',
    'assets/components/components.css',
    'assets/components/content-list.js',
    'templates/components/hugo/content-list.html',
    'templates/components/hugo/downloads.html',
    'templates/components/hugo/navigation.html',
    'templates/components/hugo/pricing.html',
    'templates/components/plain/content-list.html',
    'templates/components/plain/downloads.html',
    'templates/components/plain/navigation.html',
    'templates/components/plain/pricing.html',
    'examples/components/build-a-repeatable-routine.html',
    'examples/components/data.en.json',
    'examples/components/data.zh-CN.json',
    'examples/components/define-your-goal.html',
    'examples/components/describe-a-problem.html',
    'examples/components/en-build-a-repeatable-routine.html',
    'examples/components/en-define-your-goal.html',
    'examples/components/en-describe-a-problem.html',
    'examples/components/en-find-relevant-information.html',
    'examples/components/en-first-visit-checklist.html',
    'examples/components/en-index.html',
    'examples/components/en-mac-arm.html',
    'examples/components/en-mac-intel.html',
    'examples/components/en-organize-your-notes.html',
    'examples/components/en-plan-the-next-step.html',
    'examples/components/en-read-updates.html',
    'examples/components/en-return-with-a-question.html',
    'examples/components/en-review-the-result.html',
    'examples/components/en-start-small.html',
    'examples/components/en-understand-the-options.html',
    'examples/components/en-windows.html',
    'examples/components/en-work-with-others.html',
    'examples/components/find-relevant-information.html',
    'examples/components/first-visit-checklist.html',
    'examples/components/index.html',
    'examples/components/mac-arm.html',
    'examples/components/mac-intel.html',
    'examples/components/organize-your-notes.html',
    'examples/components/plan-the-next-step.html',
    'examples/components/read-updates.html',
    'examples/components/return-with-a-question.html',
    'examples/components/review-the-result.html',
    'examples/components/start-small.html',
    'examples/components/understand-the-options.html',
    'examples/components/windows.html',
    'examples/components/work-with-others.html',
    '.agents/skills/website-navigation/references/checklist.md',
    '.agents/skills/website-content-list/references/checklist.md',
    '.agents/skills/website-download/references/checklist.md',
)

COMMON_FILES = (
    *COMPONENT_FILES,
    "NOTICE.md", "LICENSE.zh-CN.md", "LICENSE.en.md",
    "scripts/harness_files.py", "scripts/validate_harness.py", "scripts/site_profile.py",
    "contracts/page-blueprints.json", "contracts/block-quality.json", "scripts/block_review.py", "scripts/block_dom.py", "scripts/site_quality.py", "scripts/prepare_demo_content.py",
    "assets/demo/README.md", "assets/demo/content.zh-CN.json", "assets/demo/content.en.json", "assets/demo/shared-cover.svg",
    "scripts/configure_site.py", "scripts/audit_site.py", "scripts/artifact_content.py", "scripts/local_acceptance.py",
    "scripts/prepare_site_build.py", "scripts/snapshot_site.py", "scripts/content_exceptions.py",
    "scripts/analytics_config.py", "scripts/analytics_runtime.py",
    "scripts/configure_analytics.py", "scripts/integrate_analytics.py",
    *(f"docs/build_methods/{method}.md" for method in ("hugo", "plain-static")),
    *(f"templates/content-structures/{entry[1]}.md" for entry in SITE_TEMPLATES.values()),
    *(f"docs/{name}.md" for name in DOC_NAMES),
    *(f"templates/{name}.md" for name in (
        "brief", "content", "assets", "design", "conversion", "launch", "handoff",
        "content-structure", "runtime", "content-update", "contacts", "site-version",
    )),
    "templates/candidate.json", "templates/local-acceptance.json",
    "examples/layouts/index.html", "examples/layouts/layouts.css", "examples/layouts/editorial-cover.svg",
    "assets/website-base/responsive.css", "assets/website-base/interactions.js", "templates/initialization-form.md", "templates/site-setup-form.md",
    "templates/site-profile.single.json", "templates/site-profile.multilingual.json",
    "templates/analytics.google.example.json", "templates/analytics.baidu.example.json",
    *(f".agents/skills/{name}/SKILL.md" for name in SKILLS[1:]),
    ".agents/skills/website-design/references/visual-checks.md",
    ".agents/skills/website-design/references/task-guides.json",
    ".agents/skills/website-verify/references/visual-evidence.md",
    ".agents/skills/website-verify/references/task-guides.json",
)

SOURCE_ONLY_FILES = (
    "scripts/component_examples.py", "tests/test_components.py", "tests/components.test.cjs",
    ".agents/skills/website-initialize/SKILL.md",
    "scripts/initialize_site.py", "tests/test_initialize_existing_directory.py", "templates/project-agents.txt",
    "templates/project-readme.txt", "tests/test_initialize_site.py", "tests/test_site_profile.py",
    "tests/test_demo_content.py", "tests/test_site_quality.py", "tests/test_content_exceptions.py", "tests/test_configure_site.py", "tests/test_analytics_config.py", "tests/test_audit_site.py", "tests/test_artifact_content.py",
    "tests/test_integrate_analytics.py", "tests/test_analytics_runtime_failures.py",
    "tests/test_block_review.py", "tests/block_review_fixture.py", "tests/test_local_acceptance.py", "tests/test_analytics_pageviews.py", "tests/test_prepare_site_build.py", "tests/test_snapshot_site.py",
)


def required_files(kind: str, entry: str = "AGENTS.md") -> tuple[str, ...]:
    """按源或终端角色返回精确清单，不通过递归复制扩大范围。"""
    base = (entry, "README.md", "harness.json", *COMMON_FILES)
    if kind == "harness":
        # 源可保留忽略配置；下游不要求复制，也不禁止用户自己的同名文件。
        return (*base, ".gitignore", *SOURCE_ONLY_FILES)
    return (*base, ".harness/upstream-lock.json", ".harness/site-profile.json", ".harness/analytics.json")


def ensure_plain_path(path: Path) -> None:
    """逐级拒绝符号链接及 Windows 重解析点，缺席部分由调用者创建。"""
    for item in (*reversed(path.parents), path):
        if not item.exists() and not item.is_symlink():
            continue
        info = item.lstat()
        attributes = getattr(info, "st_file_attributes", 0)
        if stat.S_ISLNK(info.st_mode) or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"linked or reparse path is not allowed: {item}")
