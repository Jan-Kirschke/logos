%==============================================================
% Facts — concrete entities populated into the KG
% Equivalent to the curated YAML facts that will live in
% /facts/*.yaml in the full Logos system.
%==============================================================

% Birds — these are concrete entities of the appropriate sub-class.
% The taxonomy rules in rules.lp lift them to bird/1.
sparrow(tweety).
penguin(pingu).
ostrich(strauss).
kiwi(kira).
eagle(eddie).
robin(rocky).

% A bird whose species is unknown but the genus is known.
% Demonstrates: with no ab_fly marker, the default fires.
bird(mystery_bird).

% Mammals
platypus(perry).
bat(batman).
dog(rex).
