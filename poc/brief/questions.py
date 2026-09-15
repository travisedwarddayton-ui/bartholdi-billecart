"""The research questions, one per thing the four pages must know (design 5.1).

Data, not code: the research node embeds each question with the instruction below and
retrieves the closest primary evidence. Changing a question changes inputs_sha.
"""
INSTRUCTION = ("Instruct: Given a question about the Billecart Lovers pilot, retrieve the passages "
               "that answer it\nQuery: ")

QUESTIONS = [
    {"question_id": "Q01", "page": "value", "purpose": "the pain in the house's own words",
     "question": "What problem does Billecart-Salmon say it has with knowing and reaching its best clients?"},
    {"question_id": "Q02", "page": "value", "purpose": "who the community should reach next",
     "question": "Beyond the ten best clients, who are the next hundred and the next thousand, and who drinks another brand?"},
    {"question_id": "Q03", "page": "data", "purpose": "what data exists and what does not",
     "question": "Does the house hold a list of final buyers, and who owns the relationship with the buyer in the United Kingdom?"},
    {"question_id": "Q04", "page": "data", "purpose": "the account as the unit of record",
     "question": "What is the unit of record in the pilot: the account or the individual, and what is never available as a filter?"},
    {"question_id": "Q05", "page": "information", "purpose": "the nine accounts and their verification",
     "question": "Which UK accounts are mapped and which are verified or still to confirm?"},
    {"question_id": "Q06", "page": "information", "purpose": "the comparison brands",
     "question": "Which comparison brands are used as benchmarks and what does each do differently?"},
    {"question_id": "Q07", "page": "business_case", "purpose": "the commercial model floated on the call",
     "question": "How would the pilot be paid for: setup fee, monthly subscription per venue, referral, analytics sold back?"},
    {"question_id": "Q08", "page": "business_case", "purpose": "what the house can afford and what is speculative",
     "question": "Can the house pay much, and is a revenue uplift promise credible?"},
    {"question_id": "Q09", "page": "business_case", "purpose": "the alternative the corpus names",
     "question": "What do Nielsen or Kantar do for luxury brands and how is that different from the pilot?"},
    {"question_id": "Q10", "page": "business_case", "purpose": "the timeline",
     "question": "What happens on day 0, day 15 and day 90 of the pilot?"},
    {"question_id": "Q11", "page": "value", "purpose": "replication beyond the UK",
     "question": "How does the pilot extend to other countries such as Germany, and who keeps the intellectual property?"},
    {"question_id": "Q12", "page": "information", "purpose": "the social reconnaissance idea and its status",
     "question": "What was explored about Instagram and LinkedIn reconnaissance of known consumers, and why was it superseded?"},
    {"question_id": "Q13", "page": "value", "purpose": "the guardrails as value",
     "question": "What does the pilot deliberately exclude: buyer file, dedicated venue, silent profiling, conglomerate scale?"},
    {"question_id": "Q14", "page": "information", "purpose": "what the merchant sources show",
     "question": "Which merchants list Billecart-Salmon together with Bollinger and Pol Roger, and where is Petrossian?"},
    {"question_id": "Q15", "page": "data", "purpose": "the UK as the market",
     "question": "Why the United Kingdom for the presentation, and what is its rank as a champagne market?"},
    {"question_id": "Q16", "page": "value", "purpose": "how the community grows",
     "question": "How does the community grow: partner invites, person opts in, one plus one, referral?"},
]
