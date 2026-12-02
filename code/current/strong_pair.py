"""The specified integer pair-sum relaxation, solved with SciPy/HiGHS."""
import time
import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix


def model(flat, agents):
    start = time.perf_counter()
    data = np.asarray(flat, dtype=np.int64).reshape((-1, 2, agents))
    if np.any(data < 0) or np.any(data > 2**24):
        raise ValueError('Profile outside certified integer domain')
    q = np.zeros(agents, dtype=np.int64)
    weights = np.zeros((agents, agents), dtype=np.int64)
    for f, b in data:
        q = np.maximum(q, np.minimum(f, b))
        weights = np.maximum(weights, np.minimum(f[:, None]+f[None, :], b[:, None]+b[None, :]))
    np.fill_diagonal(weights, 0)
    aa, bb = np.where(np.triu(weights, 1) > 0)
    w = weights[aa, bb]
    upper = np.maximum(q, weights.max(axis=1))
    n = len(aa)
    a = coo_matrix((np.ones(2*n), (np.repeat(np.arange(n),2), np.column_stack((aa,bb)).ravel())),
                  shape=(n, agents)).tocsc()
    return q, upper, a, aa, bb, w, time.perf_counter()-start


def evaluate(flat, agents, seconds=0.020):
    start = time.perf_counter()
    q, upper, a, aa, bb, w, build_s = model(flat, agents)
    if not len(w):
        return int(q.sum()), 0, build_s, 0.0
    solve_start = time.perf_counter()
    result = milp(np.ones(agents), integrality=np.ones(agents), bounds=Bounds(q, upper),
                  constraints=LinearConstraint(a, w, np.full(len(w), np.inf)),
                  options=dict(time_limit=seconds, mip_rel_gap=0.0))
    solve_s = time.perf_counter()-solve_start
    if result.status != 0:
        return -1, int(result.status), build_s, solve_s
    x = np.rint(result.x).astype(np.int64)
    good = (np.all(np.abs(x-result.x) <= 1e-6) and np.all(x >= q) and np.all(x <= upper)
            and np.all(x[aa]+x[bb] >= w) and abs(result.fun-int(x.sum())) <= 1e-6
            and abs(result.mip_dual_bound-result.fun) <= 1e-6 and int(x.sum()) <= 2**24)
    return (int(x.sum()) if good else -1), (0 if good else 99), build_s, solve_s


def joint_milp(flat, agents, seconds=2.0):
    profiles = np.asarray(flat,dtype=np.int64).reshape((-1,2,agents))
    groups = len(profiles)
    if groups == 0:
        return dict(status=0,value=0)
    upper = profiles.max(axis=(0,1))
    ri, ci, vals, rhs = [], [], [], []
    for i,(f,b) in enumerate(profiles):
        for a in np.flatnonzero(np.maximum(f,b)):
            row=len(rhs); ri.extend([row,row]); ci.extend([int(a),agents+i]); vals.extend([1,int(b[a]-f[a])]); rhs.append(int(b[a]))
    mat=coo_matrix((vals,(ri,ci)),shape=(len(rhs),agents+groups)).tocsc()
    res=milp(np.r_[np.ones(agents),np.zeros(groups)],integrality=np.ones(agents+groups),
             bounds=Bounds(np.zeros(agents+groups),np.r_[upper,np.ones(groups)]),
             constraints=LinearConstraint(mat,rhs,np.full(len(rhs),np.inf)),
             options=dict(time_limit=seconds,mip_rel_gap=0.0))
    value=None
    if res.status==0:
        x=np.rint(res.x).astype(np.int64)
        if np.max(abs(x-res.x))>1e-6 or np.any(mat@x < np.asarray(rhs)-1e-6) or abs(res.fun-int(x[:agents].sum()))>1e-6:
            raise ValueError('Joint MILP verification failed')
        value=int(x[:agents].sum())
    return dict(status=int(res.status),value=value)
