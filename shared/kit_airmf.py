"""kit_airmf: the NIST AI Risk Management Framework 1.0 (AI 100-1, January 2023) Core subcategories, by ID with a
short paraphrase of each, for the AI system register (kit-airegister, 1.8.18). The paraphrases are Kit's own short
reminders of each outcome; the framework's own text is the authority.
"""
import re

FUNCTIONS = ("GOVERN", "MAP", "MEASURE", "MANAGE")
ABBREV = {"GV": "GOVERN", "GOV": "GOVERN", "GOVERN": "GOVERN", "MP": "MAP", "MAP": "MAP", "MS": "MEASURE",
          "MEAS": "MEASURE", "MEASURE": "MEASURE", "MG": "MANAGE", "MAN": "MANAGE", "MANAGE": "MANAGE"}

CORE = {
    "GOVERN 1.1": "Legal and regulatory requirements for AI are understood, managed, and documented",
    "GOVERN 1.2": "Trustworthy-AI characteristics are built into policies, processes, and practices",
    "GOVERN 1.3": "How much risk management a system needs is set by the organization's risk tolerance",
    "GOVERN 1.4": "The risk management process and its outcomes are set by transparent policies and controls",
    "GOVERN 1.5": "Ongoing monitoring and periodic review are planned, with roles and responsibilities",
    "GOVERN 1.6": "AI systems are inventoried, with resources given by the organization's risk priorities",
    "GOVERN 1.7": "AI systems are decommissioned and phased out safely, without adding risk or trust loss",
    "GOVERN 2.1": "Roles, responsibilities, and lines of communication for AI risks are documented and clear",
    "GOVERN 2.2": "Staff and partners are trained to manage AI risks in their roles",
    "GOVERN 2.3": "Executive leadership takes responsibility for decisions about AI risks",
    "GOVERN 3.1": "Decisions across the AI lifecycle draw on a diverse team",
    "GOVERN 3.2": "Roles for human-AI configurations and oversight are defined",
    "GOVERN 4.1": "Policies foster critical thinking and a safety-first mindset in design and use",
    "GOVERN 4.2": "Teams document the risks and impacts of the AI they build and use, and share them",
    "GOVERN 4.3": "Practices support AI testing, finding incidents, and sharing information",
    "GOVERN 5.1": "Feedback from people outside the team about impacts is collected and weighed",
    "GOVERN 5.2": "Adjudicated feedback from affected people is fed back into the system's design",
    "GOVERN 6.1": "Policies cover risks from third parties, including IP and other rights",
    "GOVERN 6.2": "Contingency processes handle failures or incidents in third-party data or AI systems",
    "MAP 1.1": "The intended purpose, uses, context, and settings are understood and documented",
    "MAP 1.2": "The people who map the context bring the right range of skills and backgrounds",
    "MAP 1.3": "The organization's mission and goals for the AI are understood and documented",
    "MAP 1.4": "The business value or context of use is defined, or re-checked for a system in use",
    "MAP 1.5": "The organization's risk tolerances are determined and documented",
    "MAP 1.6": "System requirements, including socio-technical ones, are drawn out and understood",
    "MAP 2.1": "The tasks and the methods that carry them out are defined",
    "MAP 2.2": "The system's knowledge limits, and how its output is used and overseen, are documented",
    "MAP 2.3": "Scientific integrity and test, evaluation, verification, and validation are planned",
    "MAP 3.1": "The intended benefits are examined and documented",
    "MAP 3.2": "The possible costs, money and otherwise, of errors and failures are examined and documented",
    "MAP 3.3": "The targeted scope of the application is specified and documented",
    "MAP 3.4": "How operators and practitioners become proficient is defined and documented",
    "MAP 3.5": "Human oversight processes are defined and documented",
    "MAP 4.1": "Legal and technology risks of each component, third-party data and software included, are mapped",
    "MAP 4.2": "Internal risk controls for each component, third-party ones included, are identified",
    "MAP 5.1": "The likelihood and size of each identified impact are documented",
    "MAP 5.2": "Regular engagement with the people affected, and their feedback, is in place",
    "MEASURE 1.1": "Ways and metrics to measure the most significant risks are chosen and used",
    "MEASURE 1.2": "Whether the metrics fit, and whether the controls work, is checked regularly",
    "MEASURE 1.3": "Internal experts or independent assessors take part in regular assessments",
    "MEASURE 2.1": "Test sets, metrics, and the tools used in testing are documented",
    "MEASURE 2.2": "Evaluations that involve people meet the requirements for human-subject research",
    "MEASURE 2.3": "Performance or assurance criteria are measured and shown, in conditions like use",
    "MEASURE 2.4": "Functionality and behaviour are monitored in production",
    "MEASURE 2.5": "The system is shown to be valid and reliable, with its limits documented",
    "MEASURE 2.6": "The system is evaluated regularly for safety risks",
    "MEASURE 2.7": "Security and resilience are evaluated and documented",
    "MEASURE 2.8": "Transparency and accountability risks are examined and documented",
    "MEASURE 2.9": "The model is explained, validated, and documented, and its output read in context",
    "MEASURE 2.10": "Privacy risk is examined and documented",
    "MEASURE 2.11": "Fairness and bias are evaluated and the results documented",
    "MEASURE 2.12": "Environmental impact and sustainability are assessed and documented",
    "MEASURE 2.13": "Whether the measurement processes themselves work is evaluated and documented",
    "MEASURE 3.1": "Existing, unexpected, and emerging risks are identified and tracked",
    "MEASURE 3.2": "Risks that are hard to assess with current methods are tracked another way",
    "MEASURE 3.3": "Users and affected people can report problems and appeal outcomes",
    "MEASURE 4.1": "Measurement fits the deployment context and draws on domain experts",
    "MEASURE 4.2": "Trustworthiness measured in the deployment context is checked with domain experts",
    "MEASURE 4.3": "Improvements or declines in performance are identified and documented",
    "MANAGE 1.1": "Whether the system meets its purpose, and whether to go ahead, is decided",
    "MANAGE 1.2": "Treating documented risks is prioritised by impact, likelihood, and resources",
    "MANAGE 1.3": "Responses to high-priority risks are planned and documented (mitigate, transfer, avoid, accept)",
    "MANAGE 1.4": "Remaining risks to users and others are documented",
    "MANAGE 2.1": "The resources to manage AI risks are weighed, with workable non-AI alternatives",
    "MANAGE 2.2": "Ways to sustain the value of deployed systems are in place",
    "MANAGE 2.3": "There are procedures to respond to and recover from a newly found risk",
    "MANAGE 2.4": "There are ways to supersede, disengage, or turn off a system that strays from its intended use",
    "MANAGE 3.1": "Risks and benefits from third-party resources are monitored, with controls applied",
    "MANAGE 3.2": "Pre-trained models used in development are monitored as part of regular maintenance",
    "MANAGE 4.1": "Post-deployment monitoring is in place: user input, appeal and override, decommissioning, "
                  "incident response, recovery, and change management",
    "MANAGE 4.2": "Measurable improvement activities are built into system updates",
    "MANAGE 4.3": "Incidents and errors are shared with those affected, and tracked, responded to, and recovered from",
}

ID_RX = re.compile(r"\b(GOVERN|GOV|GV|MAP|MP|MEASURE|MEAS|MS|MANAGE|MAN|MG)[\s\-_.]*(\d{1,2})\.(\d{1,2})\b", re.I)


def parse(text):
    """(known IDs in order, anything that looked like an ID but isn't one) from free text: "GV 1.6, MAP-1.1"."""
    known, unknown = [], []
    for m in ID_RX.finditer(text or ""):
        cid = f"{ABBREV[m.group(1).upper()]} {int(m.group(2))}.{int(m.group(3))}"
        target = known if cid in CORE else unknown
        if cid not in target:
            target.append(cid)
    return known, unknown


def function_of(cid):
    return cid.split()[0]
