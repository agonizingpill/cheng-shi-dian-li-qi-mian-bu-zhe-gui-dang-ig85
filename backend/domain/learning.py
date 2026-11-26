from sklearn.cluster import AffinityPropagation
from sklearn.preprocessing import StandardScaler
from sklearn.metrics.pairwise import euclidean_distances
import numpy as np

FEATURES = ('depth', 'width', 'lines')


def feature_vector(row):
    return [float(row[key]) for key in FEATURES]


def fit_cluster_plan(references):
    """Fit one stable standardization/AffinityPropagation plan.

    The returned JSON-safe document contains enough information to assign
    later third readings to the clusters selected by the original fit.
    """
    rows = list(references)
    values = [feature_vector(row) for row in rows]
    scale = StandardScaler().fit(values)
    vectors = scale.transform(values)
    model = AffinityPropagation(damping=.82, random_state=24, max_iter=400).fit(vectors)
    centers = model.cluster_centers_indices_
    if len(centers) == 0 or model.n_iter_ >= model.max_iter:
        raise ValueError('代表样传播未收敛')

    labels = [int(x) for x in model.labels_]
    center_vectors = [[float(x) for x in vectors[index]] for index in centers]
    return {
        'version': 1,
        'features': list(FEATURES),
        'reference_codes': [str(row['code']) for row in rows],
        'reference_clusters': labels,
        'exemplars': [str(rows[int(index)]['code']) for index in centers],
        'center_vectors': center_vectors,
        'mean': [float(x) for x in scale.mean_],
        'scale': [float(x) for x in scale.scale_],
        'clusters': int(len(centers)),
        'reference_count': int(len(rows)),
    }


def assign_cluster(plan, query):
    values = np.asarray(feature_vector(query), dtype=float)
    mean = np.asarray(plan['mean'], dtype=float)
    scale = np.asarray(plan['scale'], dtype=float)
    vector = ((values - mean) / scale).reshape(1, -1)
    centers = np.asarray(plan['center_vectors'], dtype=float)
    return int(euclidean_distances(vector, centers).argmin())


def calculate(data):
    plan = fit_cluster_plan(data['references'])
    query_rows = data.get('queries')
    if query_rows is not None:
        assignments = []
        for row in query_rows:
            cluster = assign_cluster(plan, row)
            assignments.append({
                'code': row.get('code'),
                'cluster': cluster,
                'exemplar': plan['exemplars'][cluster],
            })
        first_cluster = assignments[0]['cluster'] if assignments else None
        return {
            'assignments': assignments,
            'clusters': plan['clusters'],
            'reference_count': plan['reference_count'],
            'cluster_plan': plan,
        }

    cluster = assign_cluster(plan, data['query'])
    group_size = int(sum(x == cluster for x in plan['reference_clusters']))
    return {'exemplar': plan['exemplars'][cluster], 'group_size': group_size,
            'cluster': cluster, 'clusters': plan['clusters'],
            'reference_count': plan['reference_count'], 'cluster_plan': plan}
