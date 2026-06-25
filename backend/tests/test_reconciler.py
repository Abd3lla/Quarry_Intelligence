from services import Reconciler

def test_reconciler_consensus():
    # Mock source metadata
    sources = [
        {"source_id": "src_1", "trust_tier": "official"},
        {"source_id": "src_2", "trust_tier": "directory"},
        {"source_id": "src_3", "trust_tier": "unknown"}
    ]
    
    r = Reconciler(sources)
    
    # 3 candidates, 2 agree (Quarry), 1 disagrees (Industrial)
    r.add_candidate("site_type", "Quarry", "src_1", 0.9, [{"quote": "limestone quarry"}])
    r.add_candidate("site_type", "Quarry", "src_2", 0.8, [{"quote": "quarry site"}])
    r.add_candidate("site_type", "Industrial", "src_3", 0.5, [{"quote": "industrial zone"}])
    
    extraction, _ = r.resolve()
    
    assert extraction["site_type"]["value"] == "Quarry"
    # Score should be boosted above base 0.9 due to agreement and official trust tier
    assert extraction["site_type"]["confidence"] > 0.9 

def test_reconciler_abstains_without_evidence():
    sources = [{"source_id": "src_1", "trust_tier": "news"}]
    r = Reconciler(sources)
    
    # Candidate provided, but LLM failed to extract a quote (evidence is empty)
    r.add_candidate("operational_status", "Active", "src_1", 0.9, evidence=[])
    
    extraction, _ = r.resolve()
    
    # Strict rule: 0% confidence if no evidence
    assert extraction["operational_status"]["confidence"] == 0.0