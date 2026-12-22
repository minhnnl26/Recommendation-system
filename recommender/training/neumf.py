"""Shared CPU NeuMF architecture for training and loading the best weights."""

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F


class NeuMF(nn.Module):
    def __init__(self, users, items, factors=16):
        super().__init__()
        self.user_gmf = nn.Embedding(users, factors, sparse=True)
        self.item_gmf = nn.Embedding(items, factors, sparse=True)
        self.user_mlp = nn.Embedding(users, factors, sparse=True)
        self.item_mlp = nn.Embedding(items, factors, sparse=True)
        self.layers = nn.Sequential(
            nn.Linear(2 * factors, 32),
            nn.ReLU(),
            nn.Linear(32, 16),
            nn.ReLU(),
            nn.Linear(16, 8),
            nn.ReLU(),
        )
        self.output = nn.Linear(factors + 8, 1)
        for table in (self.user_gmf, self.item_gmf, self.user_mlp, self.item_mlp):
            nn.init.normal_(table.weight, std=0.05)

    def forward(self, users, items):
        gmf = self.user_gmf(users) * self.item_gmf(items)
        mlp = self.layers(
            torch.cat((self.user_mlp(users), self.item_mlp(items)), dim=-1)
        )
        return self.output(torch.cat((gmf, mlp), dim=-1)).squeeze(-1)

    @torch.inference_mode()
    def scorer(self, warm_indices, catalog_size):
        # The first MLP layer is additive in the user and item projections.
        factors = self.user_mlp.embedding_dim
        first = self.layers[0]
        item_projection = F.linear(
            self.item_mlp.weight, first.weight[:, factors:], first.bias
        )
        gmf_weights = self.output.weight[0, :factors]
        mlp_weights = self.output.weight[:, factors:]

        @torch.inference_mode()
        def scores(user):
            user_projection = F.linear(
                self.user_mlp.weight[user], first.weight[:, :factors]
            )
            mlp = self.layers[1:](item_projection + user_projection)
            mlp = F.linear(mlp, mlp_weights, self.output.bias).squeeze(-1)
            gmf = self.item_gmf.weight @ (self.user_gmf.weight[user] * gmf_weights)
            result = np.full(catalog_size, -np.inf, dtype=np.float32)
            result[warm_indices] = (mlp + gmf).numpy()
            return result

        return scores
