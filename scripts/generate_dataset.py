"""Generate synthetic anonymized candidate dataset for TalentMatch AI."""

from pathlib import Path
import pandas as pd


CANDIDATES = [
    # Python development (CAN-001 to CAN-006)
    ("CAN-001", "B.S. Computer Science", 4.0, "Python; FastAPI; SQL; PostgreSQL; REST API; Docker; Pytest; Git; AWS; Redis",
     "Built high-throughput FastAPI microservices handling 50k daily requests with PostgreSQL and Redis caching; implemented Pytest integration suites.",
     "AWS Certified Developer - Associate"),
    ("CAN-002", "B.Tech Information Technology", 2.5, "Python; Django; SQL; REST API; PostgreSQL; Git; Pytest; Linux",
     "Developed internal inventory management REST APIs using Django REST Framework and PostgreSQL with 90% automated Pytest coverage.",
     "none"),
    ("CAN-003", "M.S. Software Engineering", 6.0, "Python; FastAPI; Django; SQL; PostgreSQL; Docker; Kubernetes; AWS; CI/CD; Pytest; Git",
     "Architected multi-tenant billing backend in FastAPI and PostgreSQL deployed on AWS EKS with automated CI/CD pipelines.",
     "AWS Certified Solutions Architect - Associate"),
    ("CAN-004", "B.S. Computer Science", 1.0, "Python; Flask; SQLite; Git; HTML; CSS",
     "Created a personal task tracking REST service in Flask with SQLite persistence and basic unit tests.",
     "none"),
    ("CAN-005", "B.E. Computer Engineering", 3.5, "Python; FastAPI; SQL; MySQL; REST API; Docker; GitHub Actions; Pytest",
     "Migrated monolithic reporting scripts to containerized FastAPI endpoints with MySQL optimization and GitHub Actions CI.",
     "PCAP Certified Associate in Python Programming"),
    ("CAN-006", "M.S. Computer Science", 5.0, "Python; SQL; REST API; PostgreSQL; Celery; RabbitMQ; Docker; AWS; Redis; Pytest",
     "Engineered asynchronous document ingestion pipeline using Python, Celery, RabbitMQ, and PostgreSQL on AWS ECS.",
     "AWS Certified Developer - Associate"),

    # Data analytics (CAN-007 to CAN-012)
    ("CAN-007", "B.S. Data Science", 3.0, "SQL; Python; Pandas; Power BI; Tableau; Excel; Statistics; A/B Testing; Plotly",
     "Designed executive churn and revenue retention dashboards in Power BI backed by automated Pandas and SQL ETL pipelines.",
     "Microsoft Certified: Power BI Data Analyst Associate"),
    ("CAN-008", "M.S. Business Analytics", 4.5, "SQL; Python; Pandas; BigQuery; dbt; Tableau; Plotly; A/B Testing; Statistics; Excel",
     "Built self-serve marketing attribution data marts using BigQuery and dbt; ran product A/B experiments across 200k sessions.",
     "Google Data Analytics Professional Certificate"),
    ("CAN-009", "B.S. Mathematics", 2.0, "SQL; Python; Pandas; Excel; Tableau; Data Cleaning; Statistics",
     "Cleaned and reconciled multi-source retail sales spreadsheets into normalized SQL tables and interactive Tableau workbooks.",
     "none"),
    ("CAN-010", "B.Com Analytics", 1.0, "Excel; SQL; Power BI; Data Cleaning",
     "Automated monthly financial variance summaries in Excel and created departmental KPI dashboards in Power BI.",
     "none"),
    ("CAN-011", "M.S. Data Analytics", 5.5, "SQL; Python; Pandas; Snowflake; dbt; Looker; Plotly; Statistics; A/B Testing",
     "Led enterprise warehouse modeling in Snowflake with dbt and built forecasting notebooks in Python and Plotly.",
     "SnowPro Core Certification"),
    ("CAN-012", "B.Tech Information Technology", 2.5, "SQL; Python; Pandas; Matplotlib; Seaborn; Excel; Statistics",
     "Performed customer segmentation clustering and cohort retention analysis using Pandas and SQL.",
     "IBM Data Analyst Professional Certificate"),

    # Machine learning & AI (CAN-013 to CAN-020)
    ("CAN-013", "M.S. Artificial Intelligence", 4.0, "Python; PyTorch; Scikit-learn; SQL; Feature Engineering; Model Evaluation; Docker; MLflow; Hugging Face Transformers",
     "Fine-tuned transformer models for support ticket triage and deployed inference endpoints using Docker and MLflow tracking.",
     "TensorFlow Developer Certificate"),
    ("CAN-014", "Ph.D. Machine Learning", 5.0, "Python; PyTorch; TensorFlow; Scikit-learn; SQL; Feature Engineering; Kubernetes; AWS SageMaker; MLflow; MLOps",
     "Developed demand forecasting ensembles and production MLOps retraining pipelines on AWS SageMaker and Kubernetes.",
     "AWS Certified Machine Learning - Specialty"),
    ("CAN-015", "M.S. Data Science", 3.0, "Python; Scikit-learn; TensorFlow; Pandas; SQL; Feature Engineering; Model Evaluation; Docker",
     "Built credit risk scoring models in Scikit-learn with SHAP explainability and containerized batch scoring jobs.",
     "none"),
    ("CAN-016", "B.S. Computer Science", 1.5, "Python; Scikit-learn; Pandas; NumPy; Jupyter; Git",
     "Implemented movie recommendation prototype and sentiment classifier using Scikit-learn and TF-IDF features.",
     "DeepLearning.AI Machine Learning Specialization"),
    ("CAN-017", "M.Tech Artificial Intelligence", 3.5, "Python; PyTorch; Hugging Face Transformers; LangChain; FastAPI; SQL; Docker; Vector Databases",
     "Built retrieval-augmented technical documentation assistant with embeddings, vector search, and FastAPI evaluation harness.",
     "NVIDIA Deep Learning Institute Certificate"),
    ("CAN-018", "B.Tech Computer Science", 2.0, "Python; TensorFlow; Keras; Pandas; SQL; Model Evaluation",
     "Trained convolutional image defect detection models in TensorFlow and exported quantized models for edge QA.",
     "none"),
    ("CAN-019", "M.S. Computer Science", 6.5, "Python; PyTorch; Scikit-learn; Spark; SQL; MLOps; Kubernetes; Docker; MLflow; AWS SageMaker",
     "Scaled real-time fraud scoring pipelines processing 1M events/day with PyTorch, Spark feature stores, and MLflow.",
     "AWS Certified Machine Learning - Specialty"),
    ("CAN-020", "B.S. Statistics", 2.5, "Python; Scikit-learn; R; SQL; Feature Engineering; Statistics; Pandas",
     "Created customer lifetime value regression models and automated cross-validation benchmarks in Python and R.",
     "none"),

    # Full-stack development (CAN-021 to CAN-026)
    ("CAN-021", "B.S. Computer Science", 4.0, "JavaScript; TypeScript; React; Node.js; Next.js; PostgreSQL; REST API; Docker; Tailwind CSS; Git",
     "Built collaborative SaaS project portal using Next.js, TypeScript, Node.js APIs, and PostgreSQL with role-based access control.",
     "Meta Front-End Developer Certificate"),
    ("CAN-022", "B.Tech Computer Science", 3.0, "JavaScript; TypeScript; React; Node.js; MongoDB; REST API; HTML; CSS; Git; Jest",
     "Delivered e-commerce storefront and order management APIs with React, Express, MongoDB, and Jest component tests.",
     "none"),
    ("CAN-023", "M.S. Software Engineering", 5.5, "JavaScript; TypeScript; React; Node.js; GraphQL; PostgreSQL; Docker; AWS; CI/CD; Tailwind CSS",
     "Led full-stack redesign of analytics workbench with React, GraphQL federation, Node.js services, and AWS ECS.",
     "AWS Certified Developer - Associate"),
    ("CAN-024", "B.S. Information Systems", 1.5, "JavaScript; React; HTML; CSS; Node.js; MySQL; Git",
     "Created campus event scheduling web app using React frontend and Node.js/MySQL backend.",
     "none"),
    ("CAN-025", "B.E. Information Technology", 2.5, "JavaScript; TypeScript; React; Node.js; PostgreSQL; REST API; HTML; CSS; Docker",
     "Implemented customer onboarding portal with TypeScript React forms, Node.js REST services, and Docker Compose.",
     "MongoDB Certified Developer Associate"),
    ("CAN-026", "B.S. Software Engineering", 4.5, "TypeScript; React; Angular; Node.js; Python; PostgreSQL; GraphQL; Azure; Git",
     "Maintained enterprise healthcare scheduling portals in React and Node.js with PostgreSQL and Azure App Service.",
     "Microsoft Certified: Azure Developer Associate"),

    # Cloud computing & DevOps (CAN-027 to CAN-033)
    ("CAN-027", "B.S. Computer Science", 5.0, "AWS; Terraform; Docker; Kubernetes; Linux; CI/CD; GitHub Actions; Python; Networking; Prometheus; Grafana",
     "Automated multi-region AWS VPC and EKS cluster provisioning using Terraform modules and GitHub Actions workflows.",
     "AWS Certified Solutions Architect - Professional"),
    ("CAN-028", "B.Tech Information Technology", 3.5, "Microsoft Azure; Terraform; Docker; Kubernetes; Linux; Jenkins; Bash; Networking",
     "Migrated legacy VM workloads to Azure Kubernetes Service using Terraform and Jenkins pipelines with zero downtime.",
     "Microsoft Certified: Azure Administrator Associate"),
    ("CAN-029", "M.S. Cloud Computing", 4.0, "AWS; GCP; Terraform; Docker; Kubernetes; Ansible; Linux; Python; Prometheus; Grafana; CI/CD",
     "Implemented unified observability stack with Prometheus and Grafana across AWS and GCP Kubernetes clusters.",
     "Certified Kubernetes Administrator (CKA)"),
    ("CAN-030", "B.S. Information Technology", 2.0, "AWS; Docker; Linux; Bash; GitHub Actions; Networking",
     "Containerized internal microservices with Docker and configured automated build-and-deploy pipelines on AWS EC2.",
     "AWS Certified Cloud Practitioner"),
    ("CAN-031", "B.E. Electronics & Communication", 6.0, "AWS; Terraform; Kubernetes; Docker; Jenkins; GitLab CI; Linux; Python; Cloud Security",
     "Established DevSecOps CI/CD guardrails, automated container scanning, and Terraform state governance across 15 teams.",
     "HashiCorp Certified: Terraform Associate"),
    ("CAN-032", "B.S. Computer Engineering", 3.0, "Docker; Kubernetes; Linux; GitLab CI; Helm; Terraform; AWS; Bash",
     "Authored reusable Helm charts and GitLab CI deployment templates reducing release lead time from days to hours.",
     "Certified Kubernetes Application Developer (CKAD)"),
    ("CAN-033", "Associate in Network Administration", 1.5, "Linux; Bash; Docker; Networking; Git",
     "Managed staging Linux build servers, automated log rotation scripts, and supported Docker container deployments.",
     "CompTIA Linux+"),

    # Cybersecurity & Networking (CAN-034 to CAN-040)
    ("CAN-034", "M.Tech Cybersecurity", 4.0, "SIEM; Splunk; Incident Response; Vulnerability Assessment; Network Security; TCP/IP; Linux; Python; OWASP Top 10",
     "Led SOC Tier-2 alert triage in Splunk, wrote Python SOAR enrichment scripts, and coordinated incident containment.",
     "CompTIA Security+"),
    ("CAN-035", "B.S. Cybersecurity", 3.0, "SIEM; QRadar; Vulnerability Assessment; Penetration Testing; Network Security; TCP/IP; Linux; IAM",
     "Conducted quarterly vulnerability scans with Nessus, tracked remediation SLAs, and authored QRadar correlation rules.",
     "Certified Ethical Hacker (CEH)"),
    ("CAN-036", "B.S. Information Security", 2.0, "Splunk; Network Security; TCP/IP; Wireshark; Linux; Incident Response; Firewalls",
     "Monitored firewall and IDS logs using Splunk and Wireshark packet captures to investigate suspicious lateral traffic.",
     "CompTIA CySA+"),
    ("CAN-037", "M.S. Information Assurance", 5.5, "SIEM; Splunk; Incident Response; Cloud Security; AWS; IAM; OWASP Top 10; Python; Risk Assessment",
     "Designed enterprise IAM least-privilege policies, cloud security baselines, and tabletop incident response playbooks.",
     "CISSP Associate"),
    ("CAN-038", "B.Tech Computer Science", 2.5, "Network Security; Cisco IOS; TCP/IP; BGP; OSPF; Firewalls; VPN; Linux; Wireshark",
     "Configured redundant enterprise site-to-site VPNs, VLAN segmentation, and BGP failover across branch offices.",
     "Cisco Certified Network Associate (CCNA)"),
    ("CAN-039", "B.S. Network Engineering", 4.5, "Networking; TCP/IP; Cisco IOS; Palo Alto Firewalls; Load Balancing; DNS; Linux; Python",
     "Upgraded core campus switching fabric and automated firewall rule audits using Python Netmiko scripts.",
     "Cisco Certified Network Professional (CCNP)"),
    ("CAN-040", "B.S. Computer Science", 1.0, "Linux; TCP/IP; Wireshark; OWASP Top 10; Python",
     "Completed web application security lab assessments covering SQL injection, XSS mitigation, and packet analysis.",
     "Google Cybersecurity Certificate"),

    # Java development (CAN-041 to CAN-045)
    ("CAN-041", "B.Tech Computer Science", 4.5, "Java; Spring Boot; Microservices; SQL; PostgreSQL; Kafka; Docker; Maven; JUnit; Git",
     "Built payment settlement microservices in Java Spring Boot with Kafka event streaming and JUnit 5 test coverage.",
     "Oracle Certified Professional: Java SE Developer"),
    ("CAN-042", "M.S. Software Engineering", 6.0, "Java; Spring Boot; Hibernate; Oracle DB; REST API; Kubernetes; Docker; Jenkins; JUnit",
     "Modernized legacy banking monolith into Spring Boot microservices deployed on Kubernetes with automated Jenkins builds.",
     "Spring Professional Certification"),
    ("CAN-043", "B.E. Computer Science", 2.5, "Java; Spring Boot; MySQL; REST API; Maven; Git; JUnit",
     "Developed RESTful warehouse tracking APIs in Spring Boot and MySQL with Mockito unit test suites.",
     "none"),
    ("CAN-044", "B.S. Information Technology", 1.5, "Java; Spring; SQL; Git; HTML; CSS",
     "Implemented student course enrollment backend module using Java Servlets, JDBC, and MySQL.",
     "none"),
    ("CAN-045", "M.C.A.", 5.0, "Java; Spring Boot; Microservices; Redis; PostgreSQL; Docker; AWS; Kafka; JUnit",
     "Engineered low-latency notification gateway in Java Spring Boot with Redis rate limiting and Kafka topics.",
     "Oracle Certified Associate: Java Programmer"),

    # Database management (CAN-046 to CAN-050)
    ("CAN-046", "B.S. Information Systems", 5.0, "PostgreSQL; MySQL; SQL; Database Tuning; Backup & Recovery; Replication; Linux; Python",
     "Administered 20TB PostgreSQL clusters, tuned slow query plans, and automated point-in-time recovery drills.",
     "PostgreSQL Certified Associate"),
    ("CAN-047", "M.S. Data Engineering", 4.0, "SQL; Snowflake; PostgreSQL; MongoDB; ETL; Airflow; Python; dbt; AWS Redshift",
     "Designed Apache Airflow ETL pipelines synchronizing operational PostgreSQL tables into Snowflake analytics schemas.",
     "AWS Certified Data Engineer - Associate"),
    ("CAN-048", "B.Tech Information Technology", 3.0, "Oracle DB; SQL; PL/SQL; Performance Tuning; Data Modeling; Linux",
     "Optimized PL/SQL stored procedures and partitioning strategies reducing nightly batch processing time by 45%.",
     "Oracle Database SQL Certified Associate"),
    ("CAN-049", "B.S. Computer Science", 2.0, "MongoDB; PostgreSQL; SQL; Redis; Data Modeling; Python",
     "Created hybrid document and relational storage schemas for multi-region catalog search applications.",
     "MongoDB Certified Database Administrator"),
    ("CAN-050", "M.S. Information Systems", 6.5, "SQL Server; PostgreSQL; Always On Availability; T-SQL; Database Security; Python; Azure SQL",
     "Led high-availability SQL Server migrations to Azure SQL Managed Instance with automated auditing and failover testing.",
     "Microsoft Certified: Azure Database Administrator Associate"),

    # Software testing & QA (CAN-051 to CAN-055)
    ("CAN-051", "B.Tech Computer Science", 3.5, "Selenium; Playwright; Pytest; Python; API Testing; Postman; CI/CD; Git; SQL",
     "Built cross-browser Playwright and Pytest end-to-end regression framework integrated into GitHub Actions.",
     "ISTQB Certified Tester Foundation Level"),
    ("CAN-052", "B.S. Software Engineering", 2.5, "Cypress; JavaScript; API Testing; Postman; JMeter; Git; Agile QA",
     "Automated checkout UI tests in Cypress and executed JMeter load tests simulating 5k concurrent virtual users.",
     "ISTQB Certified Tester - Test Automation Engineer"),
    ("CAN-053", "M.S. Quality Assurance", 5.0, "Selenium; Java; TestNG; RestAssured; JMeter; Jenkins; SQL; Docker",
     "Established enterprise QA automation standards using RestAssured, Selenium Grid in Docker, and Jenkins reporting.",
     "ISTQB Advanced Level Test Manager"),
    ("CAN-054", "B.S. Information Technology", 1.5, "Manual Testing; Postman; SQL; Jira; Regression Testing; Bug Tracking",
     "Executed release regression test plans, validated REST payloads in Postman, and tracked defects in Jira.",
     "none"),
    ("CAN-055", "B.E. Software Engineering", 4.0, "Playwright; TypeScript; Python; Pytest; Performance Testing; K6; CI/CD; Docker",
     "Implemented K6 API performance benchmarks and Playwright visual regression suites catching layout defects pre-release.",
     "ISTQB Certified Tester Foundation Level"),

    # Cross-functional profiles (CAN-056 to CAN-058)
    ("CAN-056", "M.S. Computer Science", 4.5, "Python; FastAPI; SQL; Docker; AWS; React; TypeScript; PostgreSQL; Pytest",
     "Delivered full-stack ML telemetry dashboard with FastAPI backend, React TypeScript UI, and containerized AWS deployment.",
     "AWS Certified Solutions Architect - Associate"),
    ("CAN-057", "B.Tech Data Science", 3.0, "Python; SQL; Pandas; Scikit-learn; Plotly; FastAPI; Docker; Git",
     "Built interactive customer churn scoring app using Scikit-learn, FastAPI, and Plotly visualization pipelines.",
     "Google Data Analytics Professional Certificate"),
    ("CAN-058", "B.S. Computer Engineering", 2.0, "Python; Linux; Docker; SQL; Git; Bash; Networking",
     "Automated internal server health checks and log aggregation pipelines in Python and Docker.",
     "none"),

    # Controlled identical qualification pair for consistency & fairness testing (CAN-059 and CAN-060)
    ("CAN-059", "B.S. Computer Science", 3.0, "Python; SQL; REST API; FastAPI; PostgreSQL; Docker; Pytest; Git",
     "Developed RESTful inventory and reporting APIs using FastAPI and PostgreSQL with containerized Pytest integration tests.",
     "AWS Certified Developer - Associate"),
    ("CAN-060", "B.S. Computer Science", 3.0, "Python; SQL; REST API; FastAPI; PostgreSQL; Docker; Pytest; Git",
     "Developed RESTful inventory and reporting APIs using FastAPI and PostgreSQL with containerized Pytest integration tests.",
     "AWS Certified Developer - Associate"),
]


def build_dataset(output_path: Path | None = None) -> pd.DataFrame:
    """Create the 60-candidate anonymized CSV dataset."""
    columns = [
        "candidate_id",
        "degree",
        "experience_years",
        "skills",
        "projects",
        "certifications",
    ]
    df = pd.DataFrame(CANDIDATES, columns=columns)
    if output_path is None:
        output_path = Path(__file__).resolve().parents[1] / "data" / "candidates.csv"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)
    return df


if __name__ == "__main__":
    dataset = build_dataset()
    print(f"Generated {len(dataset)} anonymized candidates at data/candidates.csv")
