%==============================================================
% Defeasible reasoning rules — bird/penguin domain
%
% Demonstrates the core idiom of Default Logic in ASP:
%   conclusion(X) :- premise(X), not ab_marker(X).
%
% The "not" here is negation as failure (NAF). The rule fires
% unless the abnormality marker is explicitly derivable.
% This is precisely what classical FOL cannot express.
%==============================================================

% ---- Taxonomy: strict subClassOf relations ----
bird(X) :- sparrow(X).
bird(X) :- penguin(X).
bird(X) :- ostrich(X).
bird(X) :- kiwi(X).
bird(X) :- eagle(X).
bird(X) :- robin(X).

mammal(X) :- platypus(X).
mammal(X) :- bat(X).
mammal(X) :- dog(X).

animal(X) :- bird(X).
animal(X) :- mammal(X).

% ---- Defeasible defaults ----
% "Birds typically fly"
can_fly(X) :- bird(X), not ab_fly(X).

% "Mammals typically give live birth"
live_birth(X) :- mammal(X), not ab_live_birth(X).

% "Mammals typically don't fly" — competing default with bat exception
cannot_fly_by_default(X) :- mammal(X), not ab_mammal_flight(X).

% ---- Exception markers (the ab(x) population) ----
ab_fly(X) :- penguin(X).
ab_fly(X) :- ostrich(X).
ab_fly(X) :- kiwi(X).

ab_live_birth(X) :- platypus(X).

ab_mammal_flight(X) :- bat(X).

% Cross-default: bats fly (they are mammals but also exceptions)
can_fly(X) :- bat(X).

% ---- What we want to inspect in the stable model ----
#show bird/1.
#show mammal/1.
#show can_fly/1.
#show live_birth/1.
#show ab_fly/1.
#show ab_live_birth/1.
