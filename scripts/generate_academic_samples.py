"""Generate synthetic academic papers for the IntelliDocs student demo."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

OUT_DIR = Path(__file__).resolve().parents[1] / "sample-docs" / "academic"

PAPERS = [
    {
        "filename": "RAG_Academic_QA_2025.pdf",
        "title": "Retrieval-Augmented Generation for Academic Question Answering: A Comparative Study of Dense and Hybrid Retrieval",
        "authors": "Aarav Mehta, Sofia Iyer, Daniel Chen",
        "abstract": "Large language models often generate unsupported claims when asked questions about research papers. We study retrieval-augmented generation (RAG) for academic question answering and compare dense-only retrieval with a hybrid dense and BM25 retriever followed by reciprocal rank fusion. On 640 questions from 120 open-access papers, hybrid retrieval improves answer accuracy from 71.8% to 78.4% and raises citation precision from 0.74 to 0.83. Ablations show that query rewriting contributes 3.1 points while reranking contributes 2.2 points. We release the synthetic evaluation harness and discuss limitations including domain shift across disciplines.",
        "keywords": "retrieval-augmented generation, academic question answering, hybrid retrieval, citation verification",
        "sections": [
            ("1 Introduction", [
                "University students increasingly rely on language models to study unfamiliar subjects. However, generated answers can hallucinate facts or cite pages that do not exist. Our research problem is to improve the factual grounding of academic question answering while keeping latency acceptable for interactive study sessions.",
                "We investigate whether combining lexical and semantic retrieval helps academic queries, where exact terms such as algorithm names, dataset names and metric symbols matter as much as conceptual similarity.",
            ]),
            ("2 Related Work", [
                "Early open-domain question answering relied on sparse retrieval over Wikipedia. Later work introduced dense passage retrieval and generative readers. RAG combines a retriever with a generator and typically uses a single retrieval stage.",
                "Recent studies on scientific document search show that BM25 remains strong on terminology-heavy queries. Our work extends this line by evaluating hybrid fusion specifically for student-oriented academic questions with strict citation verification.",
            ]),
            ("3 Methodology", [
                "We implement a three-stage pipeline: (1) query rewriting, (2) candidate retrieval using dense embeddings and BM25 in parallel, and (3) reciprocal rank fusion followed by an optional cross-encoder reranker. Each retrieved chunk includes document title and page metadata.",
                "Documents are parsed into 500-token chunks with 80-token overlap. Embeddings are produced by a 768-dimensional sentence encoder. The generator receives the top six chunks and must return an answer plus supporting quotes. A deterministic verification module checks that each quote appears in the source chunk before marking a citation as verified.",
            ]),
            ("4 Datasets", [
                "We construct AcaQA-640, a synthetic benchmark with 640 questions spanning 120 papers from computer science, biology and economics. Questions are grouped into four types: definition, methodology, result and limitation. Gold evidence is annotated by two graduate students with an inter-annotator agreement of 0.86 Cohen's kappa.",
                "We also evaluate out-of-domain transfer on a smaller set of 80 medical research questions to test how retrieval behaves when the vocabulary shifts.",
            ]),
            ("5 Evaluation Metrics", [
                "Answer accuracy is measured by exact match on key facts and by rubric-based grading from 0 to 1. Citation precision is the fraction of cited quotes that are verified and relevant. Citation recall is the fraction of gold evidence spans covered by at least one citation. Latency is reported as median and 95th percentile query time.",
            ]),
            ("6 Results", [
                "Dense-only retrieval reaches 71.8% answer accuracy and 0.74 citation precision. BM25-only reaches 69.5% accuracy. The hybrid system with reciprocal rank fusion improves accuracy to 76.2% and citation precision to 0.81. Adding reranking raises accuracy further to 78.4% and citation precision to 0.83.",
                "On methodology questions the hybrid retriever is strongest, improving accuracy by 11.2 points over dense-only retrieval. The median end-to-end latency is 2.4 seconds with hybrid retrieval and 3.1 seconds with reranking. Errors are concentrated in multi-hop questions and papers with dense tables.",
            ]),
            ("7 Limitations", [
                "Our benchmark is synthetic and may not reflect the difficulty of real exam questions. The evaluation covers English documents only. The generator can still produce plausible but unsupported statements when retrieved chunks contain conflicting numbers. Finally, OCR errors from scanned papers were not modelled.",
            ]),
            ("8 Future Work", [
                "Future work should extend the benchmark to multilingual papers, incorporate table and figure understanding, and study adaptive retrieval that skips reranking for simple definition queries. We also plan to evaluate student learning outcomes through a small user study.",
            ]),
        ],
        "references": [
            "Lewis et al. (2020). Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks.",
            "Robertson and Zaragoza (2009). The Probabilistic Relevance Framework: BM25 and Beyond.",
            "Khattab and Zaharia (2020). ColBERT: Efficient and Effective Passage Search via Contextualized Late Interaction.",
        ],
    },
    {
        "filename": "Hybrid_Search_Student_Workflows_2025.pdf",
        "title": "Evaluating Hybrid Search and Citation Verification in Student Research Workflows",
        "authors": "Priya Nair, Tomasz Kowalski, Meera Shah",
        "abstract": "Students often collect dozens of PDFs for assignments and final-year projects, yet struggle to locate the right evidence quickly. We evaluate a hybrid retrieval interface that combines dense vectors with BM25 and displays page-level citations for every answer. In a controlled study with 48 postgraduate students completing literature review tasks, hybrid search reduced average task time by 27% compared with keyword search alone and improved perceived trust in AI answers from 3.1 to 4.2 on a five-point scale. Participants valued explainable verification badges and highlighted quotes.",
        "keywords": "hybrid search, student research, citation verification, human factors",
        "sections": [
            ("1 Introduction", [
                "Literature reviews require students to read, compare and cite multiple sources. Existing PDF readers offer keyword search but cannot answer questions across documents. Our research problem is to understand whether hybrid retrieval with verified citations helps students complete research tasks faster and with more confidence.",
                "We focus on students working on final-year projects and coursework assignments across engineering, business and social science disciplines.",
            ]),
            ("2 Related Work", [
                "Information retrieval research has long compared lexical and semantic search. Studies in educational technology find that students spend substantial time locating definitions and comparing methods. Prior citation-based assistants rarely expose verification status to learners.",
                "This paper contributes a mixed-methods evaluation of a hybrid search interface with transparent evidence highlighting.",
            ]),
            ("3 Methodology", [
                "We built a study platform with project-based document collections. The retrieval pipeline uses dense vectors from document chunks, BM25 keyword search and reciprocal rank fusion. An AI answer is generated from the top sources and every citation is verified against the chunk text. The interface shows an executive answer, citation cards with page numbers, and highlighted evidence in the source text.",
                "We conducted a within-subjects study where each participant completed two literature review tasks: one with keyword search and one with hybrid search plus AI answers. Tasks were counterbalanced to reduce order effects. We recorded completion time, answer quality and trust ratings, followed by semi-structured interviews.",
            ]),
            ("4 Datasets", [
                "The study corpus contains 15 synthetic research reports and lecture notes on machine learning, healthcare analytics and sustainable operations. Each document is 2 to 5 pages long. Participants received two research questions per task and had to collect three supporting quotes with page references.",
            ]),
            ("5 Evaluation Metrics", [
                "Task completion time is measured in minutes. Answer quality is scored from 0 to 5 by two independent raters using a rubric covering relevance, evidence use and accuracy. Trust and usability are self-reported on five-point Likert items. We also log the number of search queries and the fraction of verified citations viewed by each participant.",
            ]),
            ("6 Results", [
                "Mean task time fell from 18.4 minutes with keyword search to 13.4 minutes with hybrid search, a 27% reduction. Mean answer quality increased from 2.9 to 4.1 out of 5. Trust ratings improved from 3.1 to 4.2, and 39 of 48 participants rated highlighted quotes as very useful.",
                "Interview themes included faster orientation to unfamiliar topics, better confidence when writing citations, and a desire for simpler explanations of technical paragraphs. Some participants noted that automatic answers should still be checked manually.",
            ]),
            ("7 Limitations", [
                "The sample is limited to 48 postgraduate students in one university. Tasks used synthetic documents and short time windows. Self-reported trust may not predict long-term learning. The system was evaluated on desktop browsers only, and accessibility for screen-reader users was not assessed.",
            ]),
            ("8 Future Work", [
                "Future work should include longitudinal studies in real courses, integration with reference managers, support for collaborative group projects and automated explanation of extracted concepts in simpler language.",
            ]),
        ],
        "references": [
            "Robertson and Zaragoza (2009). The Probabilistic Relevance Framework.",
            "Lewis et al. (2020). Retrieval-Augmented Generation.",
            "Swanson and Fox (2023). Trust in AI-Assisted Literature Reviews.",
        ],
    },
    {
        "filename": "PEFT_Survey_2025.pdf",
        "title": "A Survey of Parameter-Efficient Fine-Tuning for Resource-Constrained Student Projects",
        "authors": "Rohan Verma, Elena Petrova, Kwame Mensah",
        "abstract": "Fine-tuning large language models requires substantial GPU memory that is often unavailable in university labs. We survey parameter-efficient fine-tuning methods including LoRA, adapters, prefix tuning and quantized low-rank adaptation. We benchmark four methods on three tasks using a single 16 GB GPU: abstract summarization, research question classification and citation span detection. LoRA with rank 8 achieves 94% of full fine-tuning accuracy while training only 0.7% of parameters. Quantized LoRA reduces peak memory by 46% with a 1.3-point accuracy drop.",
        "keywords": "parameter-efficient fine-tuning, LoRA, low-resource hardware, academic NLP",
        "sections": [
            ("1 Introduction", [
                "Students and researchers often want to adapt pretrained language models to small academic datasets, such as classifying paper sections or summarizing abstracts. Full fine-tuning is expensive and can overfit when labelled data is scarce. Our research problem is to compare parameter-efficient methods under realistic resource constraints.",
                "We focus on reproducibility using a single consumer GPU so that final-year projects can replicate the experiments.",
            ]),
            ("2 Related Work", [
                "Adapter modules insert small trainable layers inside a frozen transformer. Low-rank adaptation (LoRA) updates low-rank decomposition matrices for attention projections. Prefix tuning optimizes continuous prompts. Quantized LoRA combines 4-bit weight quantization with low-rank adapters.",
                "Prior benchmarks focus on large-scale industrial settings rather than small academic datasets, motivating our controlled comparison.",
            ]),
            ("3 Methodology", [
                "We implement all four methods on a 1.5 billion parameter decoder model. LoRA uses rank 8 and alpha 16 applied to query and value projections. Adapters use bottleneck size 64. Prefix tuning uses a prefix length of 32 tokens. Quantized LoRA combines 4-bit normalized float weights with rank 8 adapters.",
                "All experiments use AdamW with a learning rate of 2e-4, cosine decay, batch size 8 and early stopping based on validation loss. Training runs three random seeds per setting.",
            ]),
            ("4 Datasets", [
                "We use three academic datasets: PaperSum with 1,200 abstract and summary pairs; SectionClass with 4,500 paper paragraphs labelled by section type; and CiteSpan with 900 annotated citation contexts. Each dataset is split into 70% training, 15% validation and 15% test.",
            ]),
            ("5 Evaluation Metrics", [
                "We report ROUGE-L for summarization, macro F1 for section classification, and span-level F1 for citation detection. Resource metrics include peak GPU memory, trainable parameter percentage and training time per epoch. We also report standard deviation across three seeds.",
            ]),
            ("6 Results", [
                "Full fine-tuning obtains the best average score, and LoRA rank 8 retains 94% of its accuracy while updating only 0.7% of parameters. Adapters retain 91% with 2.1% trainable parameters. Prefix tuning performs worse on long summarization inputs, retaining 86% of full fine-tuning accuracy.",
                "Quantized LoRA lowers peak memory from 14.6 GB to 7.9 GB, a 46% reduction, while losing 1.3 accuracy points on average. On the small CiteSpan dataset all methods overfit after four epochs despite early stopping. Training time for LoRA is 2.6 times faster than full fine-tuning.",
            ]),
            ("7 Limitations", [
                "Our study uses a single model family and a single GPU architecture. The datasets are synthetic or semi-synthetic and smaller than industrial benchmarks. We did not evaluate generative faithfulness for long documents or newer methods such as DoRA and VeRA. Hyperparameters were tuned lightly due to compute limits.",
            ]),
            ("8 Future Work", [
                "Future work should evaluate newer low-rank variants, multi-GPU scaling and quantized adapter methods. Another direction is automatic hyperparameter selection for small datasets and combining parameter-efficient fine-tuning with retrieval-augmented generation.",
            ]),
        ],
        "references": [
            "Hu et al. (2021). LoRA: Low-Rank Adaptation of Large Language Models.",
            "Houlsby et al. (2019). Parameter-Efficient Transfer Learning for NLP.",
            "Dettmers et al. (2023). QLoRA: Efficient Finetuning of Quantized LLMs.",
        ],
    },
]


def build_paper(paper: dict[str, object]) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / str(paper["filename"])
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "PaperTitle", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=15, leading=19
    )
    meta_style = ParagraphStyle(
        "PaperMeta", parent=styles["Normal"], fontName="Helvetica", fontSize=9, leading=13
    )
    heading_style = ParagraphStyle(
        "PaperHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=16,
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "PaperBody", parent=styles["Normal"], fontName="Helvetica", fontSize=10, leading=14
    )

    story: list[object] = [
        Paragraph(str(paper["title"]), title_style),
        Spacer(1, 3 * mm),
        Paragraph(str(paper["authors"]), meta_style),
        Paragraph("Synthetic research paper generated for the IntelliDocs academic demo", meta_style),
        Spacer(1, 4 * mm),
        Paragraph("<b>Abstract.</b> " + str(paper["abstract"]), body_style),
        Paragraph("<b>Keywords:</b> " + str(paper["keywords"]), body_style),
    ]
    for heading, paragraphs in paper["sections"]:  # type: ignore[union-attr]
        story.append(Paragraph(str(heading), heading_style))
        for paragraph in paragraphs:
            story.append(Paragraph(str(paragraph), body_style))
            story.append(Spacer(1, 1.5 * mm))
    story.append(Paragraph("References", heading_style))
    for reference in paper["references"]:  # type: ignore[union-attr]
        story.append(Paragraph(str(reference), body_style))
    document = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=str(paper["title"]),
        author=",".join(str(paper["authors"]).split(",")[:2]),
    )
    document.build(story)
    return path


def main() -> None:
    for paper in PAPERS:
        path = build_paper(paper)
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
