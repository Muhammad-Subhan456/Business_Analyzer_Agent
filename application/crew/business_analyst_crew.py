"""
Business Analyst Crew - Main Orchestration
Brings together all agents and tasks into a working crew.
"""
from crewai import Crew, Process
from typing import Optional
import os
import re

from agents.tool_agents import (
    create_stock_data_agent,
    create_web_search_agent,
    create_web_scraper_agent
)
from agents.reasoning_agents import (
    create_financial_analyst_agent,
    create_competitor_analyst_agent,
    create_report_writer_agent
)
from crew.tasks import BusinessAnalysisTasks
from database.db_manager import DatabaseManager
from models.validation_models import ReportValidationModel, AnalysisMetadataModel
from crew.kickoff_utils import kickoff_with_retry


class BusinessAnalystCrew:
    """
    Business Analyst Crew - Orchestrates the full analysis workflow.
    
    Architecture:
    - Tool Agents: Fetch data (no reasoning)
    - Reasoning Agents: Analyze and synthesize
    
    Workflow:
    1. Stock Data Agent → Fetch financial data
    2. Web Search Agent → Find competitors & news
    3. Financial Analyst → Analyze financial data
    4. Competitor Analyst → Analyze competitive landscape
    5. Report Writer → Create final report
    """
    
    def __init__(self, verbose: bool = True, enable_db: bool = True):
        """
        Initialize the crew with all agents.
        
        Args:
            verbose: Enable verbose logging
            enable_db: Enable database logging and storage
        """
        self.verbose = verbose
        self.enable_db = enable_db
        
        # Initialize database if enabled
        if self.enable_db:
            self.db = DatabaseManager()
        else:
            self.db = None
        
        # Initialize Tool Agents
        self.stock_data_agent = create_stock_data_agent()
        self.web_search_agent = create_web_search_agent()
        self.web_scraper_agent = create_web_scraper_agent()
        
        # Initialize Reasoning Agents
        self.financial_analyst = create_financial_analyst_agent()
        self.competitor_analyst = create_competitor_analyst_agent()
        self.report_writer = create_report_writer_agent()
        
        # Task factory
        self.tasks = BusinessAnalysisTasks()

    def _build_research_tasks(
        self,
        ticker: str,
        company_name: str,
        period: str,
        analysis_mode: str = "full",
    ):
        """
        Phase 1–2 task graph with CrewAI-safe parallelism.

        CrewAI rule: the crew must end with at most one async task.
        Pattern: task N with async=True runs in parallel with task N+1.
          - stock (async) || search (sync)
          - financials (async) || competitors (sync)  ← last is sync
        """
        fetch_stock_task = self.tasks.fetch_stock_data_task(
            agent=self.stock_data_agent,
            ticker=ticker,
            period=period,
            async_execution=True,  # parallel with search
        )
        search_research_task = self.tasks.search_company_research_task(
            agent=self.web_search_agent,
            company_name=company_name,
            ticker=ticker,
            async_execution=False,
            analysis_mode=analysis_mode,
        )
        analyze_financials_task = self.tasks.analyze_financials_task(
            agent=self.financial_analyst,
            context_tasks=[fetch_stock_task],
            async_execution=True,  # parallel with competitors
        )
        analyze_competitors_task = self.tasks.analyze_competitors_task(
            agent=self.competitor_analyst,
            company_name=company_name,
            context_tasks=[search_research_task],
            async_execution=False,  # must be sync — crew cannot end with 2+ async
        )
        return [
            fetch_stock_task,
            search_research_task,
            analyze_financials_task,
            analyze_competitors_task,
        ]

    def _build_analysis_tasks(
        self,
        ticker: str,
        company_name: str,
        period: str,
        additional_context: str = "",
        include_news: bool = True,
        analysis_mode: str = "full",
    ):
        """Full task graph (research + report) for single-kickoff runs."""
        research = self._build_research_tasks(
            ticker, company_name, period, analysis_mode=analysis_mode
        )
        write_report_task = self.tasks.write_final_report_task(
            agent=self.report_writer,
            company_name=company_name,
            ticker=ticker,
            context_tasks=research,
            additional_context=additional_context,
            analysis_mode=analysis_mode,
        )
        return research + [write_report_task], write_report_task

    def _run_crew(self, tasks, agents=None):
        """Create and kick off crew with rate-limit retry."""
        if agents is None:
            agents = [
                self.stock_data_agent,
                self.web_search_agent,
                self.financial_analyst,
                self.competitor_analyst,
                self.report_writer,
            ]
        crew = Crew(
            agents=agents,
            tasks=tasks,
            process=Process.sequential,
            verbose=self.verbose,
            tracing=False,
        )
        return kickoff_with_retry(crew)

    def _notify(self, on_progress, stage: str, status: str):
        if on_progress:
            try:
                on_progress(stage, status)
            except Exception:
                pass

    def _pdf_context_block(self, additional_context: Optional[str]) -> str:
        if not additional_context:
            return ""
        preview = additional_context[:5000]
        return f"""

            ADDITIONAL CONTEXT FROM UPLOADED DOCUMENT:
            {preview}

            Integrate relevant insights into the appropriate report sections.
            """

    def _execute_analysis(
        self,
        ticker: str,
        company_name: Optional[str],
        period: str,
        analysis_type: str,
        additional_context: Optional[str] = None,
        on_progress=None,
    ) -> str:
        """
        Shared runner for Quick and Full analysis.

        Two-phase kickoff for real progress:
        1) Parallel research + analysis
        2) Report writing
        """
        if not company_name:
            company_name = ticker
        mode = "quick" if analysis_type.lower().startswith("quick") else "full"
        report_extra = self._pdf_context_block(additional_context)

        query_id = None
        if self.enable_db and self.db:
            try:
                query_id = self.db.create_query(
                    ticker=ticker,
                    company_name=company_name,
                    analysis_type=analysis_type,
                    period=period,
                )
                self.db.log_agent_action(
                    query_id=query_id,
                    agent_name="Crew",
                    action_summary=f"Started {analysis_type} for {ticker}",
                )
            except Exception as e:
                if self.verbose:
                    print(f"Database logging error: {e}")

        try:
            self._notify(on_progress, "prepare", "completed")
            self._notify(on_progress, "data", "running")

            research_tasks = self._build_research_tasks(
                ticker=ticker,
                company_name=company_name,
                period=period,
                analysis_mode=mode,
            )
            research_result = self._run_crew(
                research_tasks,
                agents=[
                    self.stock_data_agent,
                    self.web_search_agent,
                    self.financial_analyst,
                    self.competitor_analyst,
                ],
            )

            self._notify(on_progress, "data", "completed")
            self._notify(on_progress, "analysis", "completed")
            self._notify(on_progress, "report", "running")

            # Collect research outputs for the report writer (second kickoff)
            research_bundle = ""
            try:
                outputs = getattr(research_result, "tasks_output", None) or []
                parts = []
                for out in outputs:
                    raw = getattr(out, "raw", None) or str(out)
                    parts.append(raw[:8000])
                research_bundle = "\n\n---\n\n".join(parts)
            except Exception:
                research_bundle = str(research_result)[:20000]

            report_context = (
                f"{report_extra}\n\n"
                f"PRIOR RESEARCH AND ANALYSIS OUTPUTS:\n{research_bundle}"
            )
            # Standalone report task (no Task context deps — prior work inlined)
            write_report_task = self.tasks.write_final_report_task(
                agent=self.report_writer,
                company_name=company_name,
                ticker=ticker,
                context_tasks=[],
                additional_context=report_context,
                analysis_mode=mode,
            )
            report_result = self._run_crew(
                [write_report_task],
                agents=[self.report_writer],
            )
            report_content = str(report_result)

            self._notify(on_progress, "report", "completed")

            if self.enable_db and self.db and query_id:
                try:
                    for name, summary in [
                        ("Stock Data Agent", f"Fetched stock data for {ticker}"),
                        ("Web Search Agent", "Searched for competitors and news"),
                        ("Financial Analyst", "Analyzed financial data"),
                        ("Competitor Analyst", "Analyzed competitive landscape"),
                        ("Report Writer", "Generated final report"),
                    ]:
                        self.db.log_agent_action(
                            query_id=query_id, agent_name=name, action_summary=summary
                        )
                except Exception as e:
                    if self.verbose:
                        print(f"Database logging error: {e}")

            validated_report = self._validate_and_store_report(
                query_id=query_id,
                ticker=ticker,
                company_name=company_name,
                report_content=report_content,
                report_type=analysis_type
                if analysis_type in ("Full Analysis", "Quick Analysis")
                else ("Quick Analysis" if mode == "quick" else "Full Analysis"),
            )

            if self.enable_db and self.db and query_id:
                try:
                    self.db.update_query_status(query_id, "completed")
                except Exception as e:
                    if self.verbose:
                        print(f"Database update error: {e}")

            return validated_report

        except Exception as e:
            self._notify(on_progress, "failed", "failed")
            if self.enable_db and self.db and query_id:
                try:
                    self.db.update_query_status(query_id, "failed", str(e))
                    self.db.log_agent_action(
                        query_id=query_id,
                        agent_name="Crew",
                        action_summary=f"Analysis failed: {str(e)[:200]}",
                        status="error",
                    )
                except Exception:
                    pass
            raise

    def analyze_company(
        self,
        ticker: str,
        company_name: Optional[str] = None,
        period: str = "1y",
        additional_context: Optional[str] = None,
        on_progress=None,
    ) -> str:
        """Run full business analysis for a company."""
        return self._execute_analysis(
            ticker=ticker,
            company_name=company_name,
            period=period,
            analysis_type="Full Analysis",
            additional_context=additional_context,
            on_progress=on_progress,
        )

    def quick_analysis(
        self,
        ticker: str,
        additional_context: Optional[str] = None,
        period: str = "6mo",
        on_progress=None,
        company_name: Optional[str] = None,
    ) -> str:
        """Run a quicker, focused analysis with competitor coverage."""
        return self._execute_analysis(
            ticker=ticker,
            company_name=company_name or ticker,
            period=period,
            analysis_type="Quick Analysis",
            additional_context=additional_context,
            on_progress=on_progress,
        )
    
    def _validate_and_store_report(
        self,
        query_id: Optional[int],
        ticker: str,
        company_name: Optional[str],
        report_content: str,
        report_type: str
    ) -> str:
        """
        Validate report using Pydantic and store in database.
        
        Returns:
            Validated report content (same as input if valid)
        """
        try:
            # Validate report with Pydantic
            report_model = ReportValidationModel(
                ticker=ticker,
                company_name=company_name,
                report_content=report_content,
                report_type=report_type
            )
            
            # Extract metadata for storage
            summary = self._extract_summary(report_content)
            key_decisions = self._extract_key_decisions(report_content)
            
            # Calculate data completeness (simplified)
            data_completeness = report_model.completeness_score
            confidence_score = (report_model.completeness_score + report_model.structure_score) / 2
            
            # Store in database
            if self.enable_db and self.db and query_id:
                try:
                    # Save report
                    self.db.save_report(
                        query_id=query_id,
                        ticker=ticker,
                        report_content=report_content,
                        word_count=report_model.word_count
                    )
                    
                    # Save metadata
                    self.db.save_metadata(
                        query_id=query_id,
                        key_decisions=key_decisions,
                        data_completeness=data_completeness,
                        confidence_score=confidence_score,
                        summary=summary
                    )
                except Exception as e:
                    if self.verbose:
                        print(f"⚠️ Database storage error: {e}")
            
            if self.verbose:
                print(f"✅ Report validated - Completeness: {data_completeness:.2f}, Structure: {report_model.structure_score:.2f}")
            
            return report_content
            
        except Exception as e:
            # If validation fails, log but don't block
            if self.verbose:
                print(f"⚠️ Report validation error: {e}")
            
            # Still store the report even if validation has issues
            if self.enable_db and self.db and query_id:
                try:
                    self.db.save_report(
                        query_id=query_id,
                        ticker=ticker,
                        report_content=report_content
                    )
                except:
                    pass
            
            return report_content
    
    def _extract_summary(self, report_content: str) -> str:
        """Extract summary from report (first 200 chars or executive summary)."""
        # Try to find executive summary section
        summary_match = re.search(
            r'(?:##\s+Executive\s+Summary|#\s+Executive\s+Summary)(.*?)(?=##|$)',
            report_content,
            re.IGNORECASE | re.DOTALL
        )
        
        if summary_match:
            summary = summary_match.group(1).strip()
            # Clean up markdown
            summary = re.sub(r'[#*\-]', '', summary)
            summary = summary[:500].strip()
            return summary if len(summary) >= 50 else report_content[:500]
        
        # Fallback: first 500 chars
        return report_content[:500].strip()
    
    def _extract_key_decisions(self, report_content: str) -> str:
        """Extract key decisions/insights from report."""
        # Try to find key takeaways section
        takeaways_match = re.search(
            r'(?:##\s+Key\s+Takeaways|#\s+Key\s+Takeaways)(.*?)(?=##|$)',
            report_content,
            re.IGNORECASE | re.DOTALL
        )
        
        if takeaways_match:
            takeaways = takeaways_match.group(1).strip()
            # Clean up markdown
            takeaways = re.sub(r'[#*\-]', '', takeaways)
            return takeaways[:1000].strip()
        
        # Fallback: extract bullet points
        bullets = re.findall(r'^[-*+]\s+(.+)$', report_content, re.MULTILINE)
        if bullets:
            return ' | '.join(bullets[:5])[:1000]
        
        # Final fallback
        return "Key insights extracted from analysis"[:1000]


# Quick test function
def test_crew():
    """Test the crew with a sample ticker."""
    crew = BusinessAnalystCrew(verbose=True)
    
    print("🚀 Starting Business Analysis for AAPL...")
    print("=" * 50)
    
    result = crew.quick_analysis("AAPL")
    
    print("\n" + "=" * 50)
    print("📊 ANALYSIS COMPLETE")
    print("=" * 50)
    print(result)


if __name__ == "__main__":
    test_crew()

