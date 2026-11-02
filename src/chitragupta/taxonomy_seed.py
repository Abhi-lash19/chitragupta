"""Starting category → topic → subtopic tree (owner-editable once seeded).

Derived from non-identifying aggregates of the owner's real library (2026-11-01): 615 of 620 posts are mainly
Latin-script English; dominant themes are AI agents and coding tools, backend and system design, DevOps and
cloud, career/interview material and GitHub/open-source projects. Descriptions build each node's embedding
prototype; ``anchors`` are a few distinctive terms used as keyword evidence (never as the only signal).
GitHub is a dedicated browsing category; repository posts are also placed in their technical topic.
"""
from __future__ import annotations

GITHUB = "github"

# (slug, name, description, anchors, children)
SEED: list[tuple] = [
    ("ai", "AI & Machine Learning", "Artificial intelligence, large language models, AI agents and machine learning.", (), [
        ("ai-agents", "AI Agents", "Autonomous AI agents that plan, call tools and act; agent frameworks, multi-agent systems "
         "and the Model Context Protocol (MCP).", ("agent", "agents", "agentic", "mcp", "multi-agent"), [
            ("mcp-tools", "MCP & Tool Use", "Model Context Protocol servers, tool calling and connecting AI to tools.",
             ("mcp", "tool calling", "function calling"), []),
            ("agent-frameworks", "Agent Frameworks", "Libraries and frameworks for building AI agents and workflows.",
             ("langgraph", "crewai", "autogen", "agent framework"), []),
        ]),
        ("ai-coding", "AI Coding Tools", "AI assistants for writing software: Claude Code, Codex, Cursor, Copilot and "
         "vibe coding workflows.", ("cursor", "codex", "claude code", "copilot", "vibe coding", "windsurf"), [
            ("vibe-coding", "Vibe Coding", "Building software by prompting AI coding assistants.", ("vibe coding",), []),
        ]),
        ("prompting", "Prompting & Context Engineering", "Writing prompts, system prompts and managing the context given "
         "to language models.", ("prompt", "prompts", "prompting", "system prompt", "context engineering"), []),
        ("llms", "LLMs & Model Providers", "Large language models and their providers: ChatGPT, GPT, Claude, Gemini, "
         "Llama, model releases and comparisons.", ("chatgpt", "gpt", "gemini", "claude", "opus", "llama", "openai",
                                                    "anthropic", "llm", "llms"), []),
        ("rag", "RAG & Retrieval", "Retrieval-augmented generation, embeddings, vector databases and semantic search.",
         ("rag", "embeddings", "vector database", "retrieval", "semantic search"), []),
        ("ml", "ML Fundamentals", "Machine learning concepts: neural networks, training, fine-tuning, transformers and "
         "deep learning.", ("machine learning", "neural network", "fine-tuning", "deep learning", "transformer"), []),
    ]),
    ("engineering", "Software Engineering", "Building software: backend, architecture, databases, languages and "
     "security.", (), [
        ("backend", "Backend & APIs", "Backend development, REST and GraphQL APIs, servers, microservices and "
         "real-time systems.", ("backend", "api", "apis", "graphql", "microservices", "endpoint"), []),
        ("system-design", "System Design & Architecture", "Designing scalable systems: architecture, distributed "
         "systems, caching, load balancing and design patterns.", ("system design", "architecture", "scalability",
                                                                    "distributed systems", "design patterns"), [
            ("scalability", "Scalability & Performance", "Scaling systems, performance tuning, caching and latency.",
             ("scalability", "performance", "latency", "caching"), []),
            ("design-patterns", "Design Patterns", "Software design patterns and architectural styles.",
             ("design patterns", "design pattern"), []),
        ]),
        ("databases", "Databases", "Databases and data storage: SQL, PostgreSQL, MySQL, MongoDB, Redis, indexing and "
         "queries.", ("database", "databases", "sql", "postgres", "postgresql", "mysql", "mongodb", "redis"), []),
        ("languages", "Programming Languages", "Programming languages and their features: Python, JavaScript, "
         "TypeScript, Rust, Go and Java.", ("python", "javascript", "typescript", "rust", "golang", "java"), []),
        ("frontend", "Web & Frontend", "Web development and user interfaces: React, Next.js, HTML, CSS and design of "
         "web apps.", ("frontend", "react", "next.js", "css", "html"), []),
        ("security", "Security", "Application and infrastructure security: authentication, authorization, OAuth, "
         "JWT, vulnerabilities and encryption.", ("security", "authentication", "authorization", "oauth", "jwt",
                                                  "vulnerability"), []),
    ]),
    ("devops", "DevOps & Cloud", "Running software: containers, cloud platforms, Linux, deployment, networking "
     "and observability.", (), [
        ("containers", "Containers & Kubernetes", "Docker containers, Kubernetes clusters, Helm and container "
         "orchestration.", ("docker", "kubernetes", "k8s", "container", "containers", "helm"), []),
        ("cloud", "Cloud Platforms", "Cloud providers and services: AWS, Azure, Google Cloud, serverless and cloud "
         "infrastructure.", ("aws", "azure", "gcp", "cloud", "serverless"), []),
        ("linux", "Linux & Command Line", "Linux, shells, Bash, terminals and command-line tools.",
         ("linux", "bash", "shell", "terminal", "command line"), []),
        ("deployment", "CI/CD & Deployment", "Continuous integration and delivery, deployment pipelines and GitHub "
         "Actions.", ("ci/cd", "deploy", "deployment", "github actions", "pipeline"), []),
        ("networking", "Networking", "Computer networking: TCP/IP, DNS, HTTP, load balancers and proxies.",
         ("network", "networking", "tcp", "dns", "load balancer"), []),
        ("observability", "Observability", "Monitoring, logging, metrics, tracing and alerting.",
         ("monitoring", "logging", "observability", "metrics", "tracing"), []),
    ]),
    ("career", "Career & Learning", "Growing as an engineer: interviews, courses, career advice and productivity.", (), [
        ("interviews", "Interviews", "Preparing for technical and coding interviews, LeetCode and system design "
         "interviews.", ("interview", "interviews", "leetcode"), []),
        ("courses", "Courses & Cheat Sheets", "Free courses, tutorials, roadmaps, cheat sheets and study resources.",
         ("course", "courses", "cheat sheet", "roadmap", "tutorial"), []),
        ("career-growth", "Career Growth", "Jobs, hiring, salaries, promotions and advice for software engineers.",
         ("career", "hiring", "salary", "jobs"), []),
        ("productivity", "Productivity & Habits", "Productivity, focus, learning habits and personal workflows.",
         ("productivity", "habits", "deep work"), []),
    ]),
    (GITHUB, "GitHub", "Repositories shared from GitHub, ready for future GitHub Stars import.", (), [
        ("gh-dev-tools", "Developer Tools", "GitHub repositories of developer tools, CLIs, editors and utilities.",
         ("cli", "tool", "editor"), []),
        ("gh-ai-ml", "AI/ML", "GitHub repositories for AI, machine learning, LLMs and agents.",
         ("llm", "agent", "model", "ai"), []),
        ("gh-libraries", "Libraries & Frameworks", "GitHub repositories of programming libraries and frameworks.",
         ("library", "framework", "sdk"), []),
        ("gh-projects", "Open-Source Projects", "Open-source applications and projects on GitHub.",
         ("open source", "self-hosted", "app"), []),
        ("gh-devops", "DevOps", "GitHub repositories for DevOps, infrastructure, containers and deployment.",
         ("docker", "kubernetes", "infrastructure", "deploy"), []),
        ("gh-learning", "Learning Resources", "GitHub repositories of tutorials, awesome lists, books and study "
         "material.", ("awesome", "tutorial", "roadmap", "learn"), []),
    ]),
    ("business", "Business & Ideas", "Startups, products, marketing and money.", (), [
        ("startups", "Startups & Products", "Building startups and products, founders and product strategy.",
         ("startup", "founder", "product"), []),
        ("marketing", "Marketing & Growth", "Marketing, audience growth, content and sales.",
         ("marketing", "growth", "audience", "sales"), []),
        ("money", "Money & Finance", "Personal finance, investing, pricing and revenue.",
         ("money", "finance", "investing", "revenue"), []),
    ]),
]
