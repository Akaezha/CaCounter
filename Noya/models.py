from pydantic import BaseModel, Field


class ScrapedPage(BaseModel):
    url: str
    title: str
    text: str


class ScrapeResult(BaseModel):
    start_url: str
    pages: list[ScrapedPage]
    sitemap_urls: list[str] = Field(default_factory=list)


class KnowledgeTableRow(BaseModel):
    cells: list[str]


class KnowledgeTable(BaseModel):
    name: str = Field(description="Table file name without extension, e.g. '01_Специалисты'")
    description: str
    search_prompt: str
    columns: list[str]
    rows: list[KnowledgeTableRow]


class StructuredKnowledge(BaseModel):
    company_name: str = Field(description="Company name as found on the site, in Russian")
    tables: list[KnowledgeTable]
    usage_rules: str = Field(description="Combined usage-rules block for all tables, in Russian")
    unresolved_notes: str = Field(
        default="",
        description="Facts that could not be confirmed or conflicted between sources",
    )


class AgentPromptResult(BaseModel):
    instructions: str = Field(description="Final Russian-language system prompt for the agent")


class GDriveUpload(BaseModel):
    file_name: str
    web_view_link: str


class PipelineResult(BaseModel):
    workflow_id: str
    company_name: str
    knowledge_table_names: list[str]
    gdrive_uploads: list[GDriveUpload]
