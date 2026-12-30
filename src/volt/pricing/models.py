"""Prices per index point. Rates and volatilities are annual decimals."""
import numpy as np
from scipy.special import ndtr
from scipy.optimize import brentq, bisect
from scipy.special import roots_legendre
from scipy.stats import binom

_NODES, _WEIGHTS = roots_legendre(512)


def black(f, k, t, r, vol, sign=1):
    discount = np.exp(-r*t)
    if t <= 0 or vol <= 0:
        return discount * max(sign*(f-k), 0)
    width = vol*np.sqrt(t)
    d = np.log(f/k)/width + width/2
    return discount*sign*(f*ndtr(sign*d)-k*ndtr(sign*(d-width)))


def bsm(s, k, t, r, q, vol, sign=1):
    return black(s*np.exp((r-q)*t), k, t, r, vol, sign)


def implied(price, f, k, t, r, sign=1, method="brent"):
    """Invert Black-76 with a bounded Newton step and a bracketed fallback."""
    if method not in ("brent", "bisection", "newton"):
        raise ValueError("Unknown implied volatility method")
    if not np.isfinite([price,f,k,t,r]).all() or f<=0 or k<=0 or t<=0 or sign not in (-1,1):
        return np.nan
    lower = black(f, k, t, r, 0, sign)
    upper = np.exp(-r*t)*(f if sign == 1 else k)
    if t <= 0 or not lower < price < upper:
        return np.nan
    def error(v):
        return black(f,k,t,r,v,sign)-price
    high = 1.
    while error(high)<0 and high<128:
        high *= 2
    if error(high)<0:
        return np.nan
    if method=="bisection":
        return bisect(error,0,high,xtol=1e-12)
    if method=="newton":
        vol = .2
        for _ in range(20):
            d = np.log(f/k)/(vol*np.sqrt(t))+vol*np.sqrt(t)/2
            vega = np.exp(-r*t-d*d/2)*f*np.sqrt(t/(2*np.pi))
            if vega<1e-12:
                break
            updated = vol-error(vol)/vega
            if not 0<updated<high:
                break
            if abs(updated-vol)<1e-12:
                return updated
            vol = updated
    return brentq(error,0,high)


def greeks(s, k, t, r, q, vol, sign=1):
    d = (np.log(s/k)+(r-q+vol**2/2)*t)/(vol*np.sqrt(t))
    density = np.exp(-d*d/2-q*t)/np.sqrt(2*np.pi)
    delta = sign*np.exp(-q*t)*ndtr(sign*d)
    gamma = density/(s*vol*np.sqrt(t))
    vega = density*s*np.sqrt(t)
    rho = sign*k*t*np.exp(-r*t)*ndtr(sign*(d-vol*np.sqrt(t)))
    theta = -vega*vol/(2*t)+q*s*delta-r*rho/t
    vanna = -density*(d-vol*np.sqrt(t))/vol
    volga = vega*d*(d-vol*np.sqrt(t))/vol
    charm = -(greek_delta(s,k,t+1e-5,r,q,vol,sign)-delta)/1e-5
    return dict(delta=delta, gamma=gamma, vega=vega, theta=theta, rho=rho,
                vanna=vanna, volga=volga, charm=charm)


def greek_delta(s,k,t,r,q,vol,sign):
    d = (np.log(s/k)+(r-q+vol**2/2)*t)/(vol*np.sqrt(t))
    return sign*np.exp(-q*t)*ndtr(sign*d)


def tree(s,k,t,r,q,vol,sign=-1,steps=500,american=True):
    dt = t/steps
    u = np.exp(vol*np.sqrt(dt))
    p = (np.exp((r-q)*dt)-1/u)/(u-1/u)
    if not 0 <= p <= 1:
        raise ValueError("Increase tree steps")
    spots = s*u**(2*np.arange(steps+1)-steps)
    values = np.maximum(sign*(spots-k),0)
    if not american:
        return np.exp(-r*t)*np.dot(values, binom.pmf(np.arange(steps+1),steps,p))
    for _ in range(steps):
        spots = spots[:-1]*u
        values = np.maximum(sign*(spots-k),np.exp(-r*dt)*((1-p)*values[:-1]+p*values[1:]))
    return values[0]


def baw(s,k,t,r,q,vol,sign=-1):
    """Barone-Adesi–Whaley early exercise premium for positive rates."""
    european = bsm(s,k,t,r,q,vol,sign)
    if sign == 1 and q <= 0:
        return european
    if r <= 0:
        raise ValueError("BAW requires a positive rate")
    n = 2*(r-q)/vol**2
    exponent = (1-n+sign*np.sqrt((n-1)**2+8*r/(vol**2*(-np.expm1(-r*t)))))/2
    def premium(x):
        return (sign-greek_delta(x,k,t,r,q,vol,sign))*x/exponent
    def gap(x):
        return sign*(x-k)-bsm(x,k,t,r,q,vol,sign)-premium(x)
    boundary = brentq(gap,k*1e-6,k) if sign < 0 else brentq(gap,k,k*1e6)
    if sign*(s-boundary) >= 0:
        return sign*(s-k)
    return european+premium(boundary)*(s/boundary)**exponent


def monte_carlo(s,k,t,r,q,vol,sign=1,paths=100000,seed=42):
    z = np.random.default_rng(seed).normal(size=paths)
    terminal = s*np.exp((r-q-vol**2/2)*t+vol*np.sqrt(t)*z)
    payoff = np.exp(-r*t)*np.maximum(sign*(terminal-k),0)
    return payoff.mean(), payoff.std(ddof=1)/np.sqrt(paths)


def finite_difference(s,k,t,r,q,vol,sign=1,steps=300):
    from scipy.linalg import solve_banded
    grid = np.linspace(0,4*max(s,k),steps+1)
    values = np.maximum(sign*(grid-k),0)
    i = np.arange(1,steps)
    dt = t/steps
    lower = -dt*(vol**2*i*i-(r-q)*i)/2
    upper = -dt*(vol**2*i*i+(r-q)*i)/2
    matrix = np.array([np.r_[0,upper[:-1]],1+dt*(vol**2*i*i+r),np.r_[lower[1:],0]])
    for j in range(1,steps+1):
        values[[0,-1]] = np.maximum(sign*(grid[[0,-1]]*np.exp(-q*j*dt)-k*np.exp(-r*j*dt)),0)
        rhs = values[1:-1].copy()
        rhs[0] -= lower[0]*values[0]
        rhs[-1] -= upper[-1]*values[-1]
        values[1:-1] = solve_banded((1,1),matrix,rhs)
    return np.interp(s,grid,values)


def sabr(f,k,t,alpha,rho,nu,beta=0.5):
    log_fk = np.log(f/k)
    scale = (f*k)**((1-beta)/2)
    z = nu*scale*log_fk/alpha
    x = np.log((np.sqrt(1-2*rho*z+z*z)+z-rho)/(1-rho))
    ratio = np.divide(z,x,out=np.ones_like(z),where=np.abs(z)>1e-7)
    correction = ((1-beta)**2*alpha**2/(24*scale**2)+rho*beta*nu*alpha/(4*scale)
                  +(2-3*rho*rho)*nu**2/24)
    return alpha*ratio*(1+t*correction)/(scale*(1+(1-beta)**2*log_fk**2/24+(1-beta)**4*log_fk**4/192))


def heston(f,k,t,r,v0,kappa,theta,xi,rho):
    """Forward-normalised characteristic function with Gauss–Legendre quadrature."""
    u,w = (_NODES+1)*400,_WEIGHTS*400
    z = u-0.5j
    b = kappa-rho*xi*1j*z
    d = np.sqrt(b*b+xi*xi*(z*z+1j*z))
    g = (b-d)/(b+d)
    e = np.exp(-d*t)
    phi = np.exp(kappa*theta/xi**2*((b-d)*t-2*np.log((1-g*e)/(1-g)))
                 +v0*(b-d)/xi**2*(1-e)/(1-g*e))
    log_fk = np.log(np.asarray(f)/k)
    # Subtract a lognormal control variate to reduce quadrature error near zero.
    reference = np.exp(-0.5*v0*t*(z*z+1j*z))
    integral = np.sum(np.real(np.exp(1j*log_fk[...,None]*u)*(phi-reference)/(u*u+0.25))*w,axis=-1)
    width = np.sqrt(v0*t)
    d = log_fk/width+width/2
    baseline = f*ndtr(d)-k*ndtr(d-width)
    return np.exp(-r*t)*(baseline-np.sqrt(f*k)*integral/np.pi)
