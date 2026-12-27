"""Compact policy/value foundation. No solver or training algorithm is included."""
from __future__ import annotations
from dataclasses import dataclass
import torch
from torch import nn
from .learning_env import SemanticActionKind, select_device

@dataclass(frozen=True)
class PolicyOutput:
    action_type_logits: torch.Tensor
    piece_logits: torch.Tensor
    target_logits: torch.Tensor
    anchor_logits: torch.Tensor
    wait_logits: torch.Tensor
    value: torch.Tensor
    target_anchor_logits: torch.Tensor | None = None
    placement_feasibility_logits: torch.Tensor | None = None

class OrigamoPolicy(nn.Module):
    def __init__(self, hidden_dim=64):
        super().__init__(); h=hidden_dim
        self.kind=nn.Embedding(8,8); self.state=nn.Embedding(8,8); self.group=nn.Embedding(256,8); self.variant=nn.Embedding(256,8)
        self.piece_type=nn.Embedding(8,8); self.orientation=nn.Embedding(4,4); self.level=nn.Embedding(113,8); self.difficulty=nn.Embedding(3,4); self.status=nn.Embedding(4,4)
        self.board_encoder=nn.Sequential(nn.Linear(2+32,h),nn.ReLU(),nn.Linear(h,h),nn.ReLU())
        self.conveyor_encoder=nn.Sequential(nn.Linear(2+12,h),nn.ReLU(),nn.Linear(h,h),nn.ReLU())
        self.dump_encoder=nn.Sequential(nn.Linear(2+12,h),nn.ReLU(),nn.Linear(h,h),nn.ReLU())
        self.selected_encoder=nn.Sequential(nn.Linear(1+12,h),nn.ReLU(),nn.Linear(h,h),nn.ReLU())
        self.global_encoder=nn.Sequential(nn.Linear(3+16,h),nn.ReLU(),nn.Linear(h,h),nn.ReLU())
        self.context=nn.Sequential(nn.Linear(h*5,h),nn.ReLU())
        self.action_head=nn.Linear(h,5); self.anchor_head=nn.Linear(h,4); self.wait_head=nn.Linear(h,4); self.value_head=nn.Linear(h,1)
        self.piece_query=nn.Linear(h,h); self.target_query=nn.Linear(h,h)
        self.target_anchor_head=nn.Linear(h*2,4)
    @staticmethod
    def _pool(encoded,mask):
        if encoded.shape[1]==0:return encoded.new_zeros((encoded.shape[0],encoded.shape[2]))
        weight=mask.unsqueeze(-1).to(encoded.dtype); return (encoded*weight).sum(1)/weight.sum(1).clamp_min(1)
    @staticmethod
    def _masked(logits,mask): return logits.masked_fill(~mask,-1e9)
    def _pieces(self,x,encoder):
        if x.shape[1]==0:return x.new_zeros((x.shape[0],0,self.action_head.in_features),dtype=torch.float32)
        x=x.long(); categorical=torch.cat((self.piece_type(x[:,:,1].clamp(0,7)),self.orientation(x[:,:,2].clamp(0,3))),-1)
        numeric=torch.stack((x[:,:,3].float()/640.0,x[:,:,4].float()/400.0),-1); return encoder(torch.cat((numeric,categorical),-1))
    def forward(self,o):
        b=o.board.long()
        if b.shape[1]:
            bcat=torch.cat((self.kind(b[:,:,3].clamp(0,7)),self.state(b[:,:,4].clamp(0,7)),self.group(b[:,:,5].clamp(0,255)),self.variant(b[:,:,6].clamp(0,255))),-1)
            benc=self.board_encoder(torch.cat((b[:,:,1:3].float()/torch.tensor([640.,400.],device=b.device),bcat),-1))
        else:benc=torch.zeros((b.shape[0],0,self.action_head.in_features),device=b.device)
        cenc=self._pieces(o.conveyor,self.conveyor_encoder); denc=self._pieces(o.dump,self.dump_encoder)
        s=o.selected.long(); senc=self.selected_encoder(torch.cat((s[:,0:1].float(),self.piece_type(s[:,1].clamp(0,7)),self.orientation(s[:,2].clamp(0,3))),-1))
        g=o.global_state; genc=self.global_encoder(torch.cat((g[:,2:4]/torch.tensor([50.,5000.],device=g.device),g[:,4:5]/3.0,self.level(g[:,0].long().clamp(0,112)),self.difficulty(g[:,1].long().clamp(0,2)),self.status(g[:,4].long().clamp(0,3))),-1))
        context=self.context(torch.cat((self._pool(benc,o.board_mask),self._pool(cenc,o.conveyor_mask),self._pool(denc,o.dump_mask),senc,genc),-1))
        piece=(cenc*self.piece_query(context).unsqueeze(1)).sum(-1)/(context.shape[-1]**.5) if cenc.shape[1] else context.new_zeros((len(context),0))
        target=(benc*self.target_query(context).unsqueeze(1)).sum(-1)/(context.shape[-1]**.5) if benc.shape[1] else context.new_zeros((len(context),0))
        conditional=self.target_anchor_head(torch.cat((benc,context.unsqueeze(1).expand(-1,benc.shape[1],-1)),-1)) if benc.shape[1] else context.new_zeros((len(context),0,4))
        conditional=conditional.masked_fill(~o.target_mask.unsqueeze(-1),-1e9)
        return PolicyOutput(self._masked(self.action_head(context),o.action_type_mask),self._masked(piece,o.piece_mask),self._masked(target,o.target_mask),self._masked(self.anchor_head(context),o.anchor_mask),self._masked(self.wait_head(context),o.wait_mask),self.value_head(context).squeeze(-1),conditional)
    @staticmethod
    def sample(output):
        """Sample only structural choices; placement success is never consulted."""
        choose=lambda logits: torch.distributions.Categorical(logits=logits).sample()
        terminal=(output.action_type_logits<=-1e8).all(-1); kind=choose(output.action_type_logits); kind=torch.where(terminal,torch.full_like(kind,int(SemanticActionKind.WAIT)),kind); n=len(kind); index=torch.zeros(n,dtype=torch.long,device=kind.device); parameter=torch.zeros_like(index)
        pick=kind==SemanticActionKind.PICK; place=kind==SemanticActionKind.PLACE; wait=kind==SemanticActionKind.WAIT
        if pick.any():index[pick]=choose(output.piece_logits[pick])
        if place.any():index[place]=choose(output.target_logits[place]);parameter[place]=choose(output.anchor_logits[place])
        active_wait=wait&~terminal
        if active_wait.any():parameter[active_wait]=choose(output.wait_logits[active_wait])
        return torch.stack((kind,index,parameter),-1)

class RelationalPolicy(OrigamoPolicy):
    """Learned self-attention across visible board, belt, DUMP, and state tokens."""
    def __init__(self,hidden_dim=128,attention_layers=2,attention_heads=4,feedforward_dim=256):
        super().__init__(hidden_dim); self.object_type=nn.Embedding(5,hidden_dim)
        layer=nn.TransformerEncoderLayer(hidden_dim,attention_heads,feedforward_dim,dropout=0.0,batch_first=True,norm_first=True)
        # PPO re-evaluates the probability of actions collected by an earlier
        # forward pass. Disable stochastic Transformer dropout so probabilities
        # are reproducible for unchanged model parameters. The norm_first=True
        # architecture cannot use PyTorch's nested-tensor fast path anyway.
        self.attention=nn.TransformerEncoder(layer,attention_layers,enable_nested_tensor=False);self.relational_context=nn.Sequential(nn.Linear(hidden_dim,hidden_dim),nn.ReLU())
    def forward(self,o):
        b=o.board.long();h=self.action_head.in_features
        if b.shape[1]:
            bcat=torch.cat((self.kind(b[:,:,3].clamp(0,7)),self.state(b[:,:,4].clamp(0,7)),self.group(b[:,:,5].clamp(0,255)),self.variant(b[:,:,6].clamp(0,255))),-1)
            benc=self.board_encoder(torch.cat((b[:,:,1:3].float()/b.new_tensor([640.,400.]).float(),bcat),-1))
        else:benc=torch.zeros((b.shape[0],0,h),device=b.device)
        cenc=self._pieces(o.conveyor,self.conveyor_encoder);denc=self._pieces(o.dump,self.dump_encoder);s=o.selected.long()
        senc=self.selected_encoder(torch.cat((s[:,0:1].float(),self.piece_type(s[:,1].clamp(0,7)),self.orientation(s[:,2].clamp(0,3))),-1))
        g=o.global_state;genc=self.global_encoder(torch.cat((g[:,2:4]/g.new_tensor([50.,5000.]),g[:,4:5]/3.0,self.level(g[:,0].long().clamp(0,112)),self.difficulty(g[:,1].long().clamp(0,2)),self.status(g[:,4].long().clamp(0,3))),-1))
        tokens=torch.cat((benc+self.object_type.weight[0],cenc+self.object_type.weight[1],denc+self.object_type.weight[2],senc[:,None]+self.object_type.weight[3],genc[:,None]+self.object_type.weight[4]),1)
        mask=torch.cat((o.board_mask,o.conveyor_mask,o.dump_mask,torch.ones((len(b),2),dtype=torch.bool,device=b.device)),1)
        related=self.attention(tokens,src_key_padding_mask=~mask);weight=mask.unsqueeze(-1);context=self.relational_context((related*weight).sum(1)/weight.sum(1).clamp_min(1))
        rb=related[:,:benc.shape[1]];rc=related[:,benc.shape[1]:benc.shape[1]+cenc.shape[1]]
        piece=(rc*self.piece_query(context).unsqueeze(1)).sum(-1)/(h**.5) if rc.shape[1] else context.new_zeros((len(context),0))
        target=(rb*self.target_query(context).unsqueeze(1)).sum(-1)/(h**.5) if rb.shape[1] else context.new_zeros((len(context),0))
        conditional=self.target_anchor_head(torch.cat((rb,context.unsqueeze(1).expand(-1,rb.shape[1],-1)),-1)) if rb.shape[1] else context.new_zeros((len(context),0,4))
        conditional=conditional.masked_fill(~o.target_mask.unsqueeze(-1),-1e9)
        return PolicyOutput(self._masked(self.action_head(context),o.action_type_mask),self._masked(piece,o.piece_mask),self._masked(target,o.target_mask),self._masked(self.anchor_head(context),o.anchor_mask),self._masked(self.wait_head(context),o.wait_mask),self.value_head(context).squeeze(-1),conditional)

class LearnedOutcomePolicy(RelationalPolicy):
    """Versioned relational policy with learned outcomes and optional memory.

    The feasibility head sees only the public observation, selected piece,
    proposed target/anchor, and learned history. It never queries game rules.
    """
    def __init__(self,hidden_dim=128,attention_layers=2,attention_heads=4,feedforward_dim=256,history_length=0,recurrent=False,gru_hidden_dim=64,filter_strength=0.0,filter_floor=0.02,filter_temperature=1.0,filter_bias=0.0):
        super().__init__(hidden_dim,attention_layers,attention_heads,feedforward_dim)
        self.history_length=history_length;self.recurrent=recurrent;self.filter_strength=float(filter_strength);self.filter_floor=float(filter_floor);self.filter_temperature=float(filter_temperature);self.filter_bias=float(filter_bias);memory=gru_hidden_dim if history_length else 0
        if history_length:
            self.history_event=nn.Sequential(nn.Linear(9,gru_hidden_dim),nn.ReLU(),nn.Linear(gru_hidden_dim,gru_hidden_dim))
            if recurrent:self.history_gru=nn.GRU(gru_hidden_dim,gru_hidden_dim,batch_first=True)
            self.history_action=nn.Linear(gru_hidden_dim,5);self.history_wait=nn.Linear(gru_hidden_dim,4);self.history_anchor=nn.Linear(gru_hidden_dim,4)
        self.feasibility=nn.Sequential(nn.Linear(16+memory,hidden_dim),nn.ReLU(),nn.Linear(hidden_dim,1))
    def _memory(self,o):
        if not self.history_length:return o.global_state.new_zeros((len(o.global_state),0))
        x=o.history.float();scale=x.new_tensor([4.,7.,3.,255.,3.,7.,64.,1.,1.]);encoded=self.history_event(x/scale);lengths=o.history_mask.sum(1).long();mask=o.history_mask.unsqueeze(-1)
        if not self.recurrent:return (encoded*mask).sum(1)/lengths.clamp_min(1).unsqueeze(-1)
        steps=torch.arange(x.shape[1],device=x.device)[None,:];source=(x.shape[1]-lengths[:,None]+steps).clamp(0,x.shape[1]-1);encoded=encoded.gather(1,source[:,:,None].expand(-1,-1,encoded.shape[-1]));encoded=encoded*(steps<lengths[:,None]).unsqueeze(-1)
        output,_=self.history_gru(encoded);memory=output[torch.arange(len(output),device=x.device),(lengths-1).clamp_min(0)]
        return memory*(lengths>0).unsqueeze(-1)
    def _feasibility(self,o,memory,target_scores):
        n,b=o.board.shape[:2]
        if not b:return o.global_state.new_zeros((n,0,4))
        target=o.board.float();selected=o.selected.float();target_features=torch.stack((target[:,:,0]/255.,target[:,:,1]/640.,target[:,:,2]/400.,target[:,:,3]/7.,target[:,:,4]/7.,target[:,:,5]/255.,target[:,:,6]/255.,(target[:,:,4]==target[:,:,3]+1).float()),-1)
        selected_features=torch.stack((selected[:,0],selected[:,1]/7.,selected[:,2]/3.),-1)[:,None,None,:].expand(-1,b,4,-1);targets=target_features[:,:,None,:].expand(-1,-1,4,-1);anchors=torch.eye(4,device=target.device)[None,None].expand(n,b,-1,-1);mem=memory[:,None,None,:].expand(-1,b,4,-1);scores=target_scores[:,:,None,None].expand(-1,-1,4,1)
        return self.feasibility(torch.cat((targets,selected_features,anchors,scores,mem),-1)).squeeze(-1).masked_fill(~o.target_mask.unsqueeze(-1),-1e9)
    def forward(self,o):
        base=super().forward(o);memory=self._memory(o);action=base.action_type_logits;wait=base.wait_logits;anchors=base.target_anchor_logits
        if self.history_length:
            action=action+self.history_action(memory);wait=wait+self.history_wait(memory);anchors=anchors+self.history_anchor(memory)[:,None,:]
            action=self._masked(action,o.action_type_mask);wait=self._masked(wait,o.wait_mask);anchors=anchors.masked_fill(~o.target_mask.unsqueeze(-1),-1e9)
        feasibility=self._feasibility(o,memory,base.target_logits);target=base.target_logits
        if self.filter_strength>0 and target.shape[1]:
            # Feasibility is auxiliary-supervised mechanical knowledge. Detach
            # it here so PPO cannot turn the classifier into an arbitrary
            # preference signal.  The three log-normalizer differences are
            # exactly log Z(t), log Z, and therefore reweight anchor, target,
            # and PLACE probabilities under one coherent distribution.
            probability=torch.sigmoid(feasibility.detach()/self.filter_temperature+self.filter_bias)
            preference=self.filter_strength*torch.log(probability.clamp_min(self.filter_floor));anchor_z=torch.logsumexp(anchors+preference,-1)-torch.logsumexp(anchors,-1)
            filtered_target=target+anchor_z;place_z=torch.logsumexp(filtered_target,-1)-torch.logsumexp(target,-1)
            anchors=anchors+preference;target=self._masked(filtered_target,o.target_mask);action=action.clone();action[:,SemanticActionKind.PLACE]+=place_z;action=self._masked(action,o.action_type_mask)
        return PolicyOutput(action,base.piece_logits,target,base.anchor_logits,wait,base.value,anchors,feasibility)
