// Tree-sitter grammar for Libero dialog (.l) files.
// Tokens follow the hand-written scanner in src/lrload.c: a state header is
// a name ending in ':', '!' starts a comment line, a line starting with '-'
// (not '->') or '/' is an option, '(--)' introduces an event, '+' a module.
module.exports = grammar({
  name: 'libero',

  extras: $ => [/\s+/],

  rules: {
    source_file: $ => repeat(choice($.option, $.comment, $.state)),

    comment: _ => token(seq('!', /[^\n]*/)),

    option: _ => token(choice(seq('-', /[^>\n][^\n]*/), seq('/', /[^\n]*/))),

    state: $ => seq(
      field('name', $.state_header),
      repeat($.superstate),
      repeat($.event_group),
    ),

    state_header: _ => token(/[A-Za-z0-9_\-]+:/),

    superstate: _ => token(seq('<', /[A-Za-z0-9_\-]+/, '>')),

    event_group: $ => seq(
      $.event_number,
      repeat1($.event_name),
      '->',
      optional(field('next', $.next_state)),
      repeat($.module),
    ),

    event_number: _ => token(seq('(', /[^)\n]*/, ')')),

    event_name: _ => /[A-Za-z0-9_\-]+/,

    next_state: _ => /[A-Za-z0-9_\-]+/,

    module: $ => seq('+', field('name', $.module_name)),

    module_name: _ => /[A-Za-z0-9_\-]+/,
  },
});
