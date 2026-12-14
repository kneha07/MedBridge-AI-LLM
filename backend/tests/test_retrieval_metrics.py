import math

from eval.retrieval_eval import ndcg


def test_perfect_ranking_scores_one():
    assert ndcg([1, 1, 1, 0, 0], n_relevant=3) == 1.0


def test_no_relevant_hit_scores_zero():
    assert ndcg([0, 0, 0, 0, 0], n_relevant=4) == 0.0


def test_single_relevant_item_matches_reciprocal_log_rank():
    assert math.isclose(ndcg([0, 0, 1, 0, 0], n_relevant=1), 1 / math.log2(4))


def test_ideal_is_capped_at_k_when_the_document_has_more_chunks():
    # 40 relevant chunks exist but only 5 fit in the list, so five hits are a perfect score.
    assert ndcg([1, 1, 1, 1, 1], n_relevant=40) == 1.0
