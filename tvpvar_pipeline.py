import numpy as np
import pandas as pd
from statsmodels.tsa.vector_ar.var_model import VAR

# Xt = p∑︂_{i=1} Φ_i*x_{t−i} + εt