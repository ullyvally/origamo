from .model import OrigamoPolicy, RelationalPolicy, LearnedOutcomePolicy

def create_model(config):
    name=config['architecture'];hidden=config['hidden_dim']
    if name=='mlp_set_v1': return OrigamoPolicy(hidden)
    if name=='relational_v1': return RelationalPolicy(hidden,config['attention_layers'],config['attention_heads'],config['feedforward_dim'])
    if name in ('relational_aux_v1','relational_history_v1','relational_recurrent_v1'):
        feature=config.get('learning_features',{});history=feature.get('history_length',0) if name!='relational_aux_v1' else 0
        return LearnedOutcomePolicy(hidden,config['attention_layers'],config['attention_heads'],config['feedforward_dim'],history,name=='relational_recurrent_v1',feature.get('gru_hidden_dim',64),feature.get('filter_strength',0.0) if feature.get('soft_filtering',False) else 0.0,feature.get('filter_floor',0.02),feature.get('filter_temperature',1.0),feature.get('filter_bias',0.0))
    raise ValueError(f'unsupported architecture: {name}')

def parameter_count(model): return sum(p.numel() for p in model.parameters() if p.requires_grad)

def configure_feasibility_filter(model,strength=None,floor=None,temperature=None,bias=None):
    """Apply parameter-free runtime filtering, including diagnostic overrides."""
    if strength is not None:
        if not hasattr(model,'feasibility'):raise ValueError('selected architecture has no feasibility predictor')
        if strength<0:raise ValueError('filter strength must be nonnegative')
        model.filter_strength=float(strength)
    if floor is not None:
        if not 0<floor<=1:raise ValueError('filter floor must be in (0, 1]')
        model.filter_floor=float(floor)
    if temperature is not None:
        if temperature<=0:raise ValueError('filter temperature must be positive')
        model.filter_temperature=float(temperature)
    if bias is not None:model.filter_bias=float(bias)
    return model
